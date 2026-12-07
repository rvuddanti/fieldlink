# ADR-001: A queue between the ingest API and the connector

Status: accepted

## Context

Devices must be able to submit reports when GitHub is slow, rate-limiting or down. GitHub's
secondary rate limits answer 403 or 429 with `Retry-After`, sometimes for minutes.

## Decision

The ingest API stores each report in PostgreSQL, then publishes a `ReportQueued v1` message to
RabbitMQ (`fieldlink.reports` → `reports.ticketing`). The Kotlin connector consumes it and
talks to GitHub. The two services never call each other synchronously on the submit path.

- **Store, then publish.** If the broker is unavailable the report stays `received`, and an
  outbox loop republishes it every 5 seconds. Delivery is at-least-once.
- **Publisher confirms** and persistent messages, so an acknowledged publish survives a
  broker restart.
- **Retries live in the connector** (`connector-core` `RetryPolicy`: exponential back-off with
  jitter, `Retry-After` honoured up to 60 s). Spring AMQP's own retry is off, so there is one
  retry policy to reason about.
- **Dead-letter queue.** A message that is unreadable, or still failing after the retry
  budget, is rejected without requeue and lands in `reports.ticketing.dlq`. The report is
  marked `failed` with the error, so operators see it without opening RabbitMQ.

## Consequences

- Submit latency does not depend on GitHub.
- At-least-once delivery means the connector must be idempotent (ADR-003).
- A blocked consumer thread sleeps during back-off. With one consumer that is acceptable for
  this volume; a high-volume version would move to delayed redelivery (a TTL retry queue).
