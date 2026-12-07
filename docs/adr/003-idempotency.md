# ADR-003: Idempotency from device to ticket

Status: accepted

## Context

Devices retry on timeouts, RabbitMQ redelivers unacknowledged messages, and an HTTP call to
GitHub can time out after GitHub created the issue. None of these may produce a duplicate
report or a duplicate issue.

## Decision

1. **Device → API.** Clients send an `Idempotency-Key` header. Keys are unique per client
   (`UNIQUE (client_id, idempotency_key)`). A replay with the same body returns the original
   report with 200; the same key with a different body returns 409. Concurrent duplicates
   are settled by the unique constraint (`INSERT … ON CONFLICT DO NOTHING`).
2. **Queue → connector.** Before creating anything the connector reads the report's status
   and skips reports already `ticketed` or `resolved`.
3. **Connector → GitHub.** GitHub has no idempotency-key header, so the connector writes a
   reference `fieldlink-report:<id>` into the issue body. Every create attempt first searches
   for that reference (`IdempotentTicketWriter`), so a create that timed out after GitHub
   succeeded is found on the retry rather than repeated.
4. **State changes are safe to repeat.** Recording the same ticket twice is a no-op; a late
   failure never overwrites an existing ticket; a redelivered ticket never reopens a resolved
   report.

## Consequences

- GitHub's search index lags by a few seconds, so a crash between create and record, followed
  by an immediate redelivery, can still produce a duplicate. The window is small; a store of
  created tickets in the connector would close it.
