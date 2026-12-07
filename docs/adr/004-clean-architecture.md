# ADR-004: Clean Architecture (ports and adapters), enforced by tests

Status: accepted

## Context

FieldLink is an integration hub: the parts most likely to change are the edges (a new
ticketing system, another broker, a different identity provider), while the rules in the
middle (report lifecycle, idempotency, retry and failure handling) should stay put. Both
services should be testable without Docker, and the structure should stay that way after
the first author leaves, not just be described in a document.

## Decision

Each service is split into layers whose dependencies point inwards only. The outer layers
know the inner ones; the inner ones know nothing about frameworks, drivers or HTTP.

**ingest-api (Python)**: `fieldlink_ingest/`

| Layer | Module | Knows about |
| --- | --- | --- |
| Composition root | `app.py` | everything; the only place that picks adapters |
| Delivery (HTTP) | `api.py`, `auth.py`, `webhooks.py` | use cases, domain, FastAPI, Pydantic |
| Use cases | `service.py` | ports, domain |
| Ports | `ports.py` | domain |
| Domain | `domain.py` | standard library only |
| Adapters | `adapters/postgres.py`, `adapters/rabbitmq.py` | ports, domain, drivers |

**connector (Kotlin)**: `services/connector`

| Layer | Package / module | Knows about |
| --- | --- | --- |
| Composition root | `config` (Spring `@Configuration`) | everything |
| Inbound adapter | `messaging` (RabbitMQ listener, `ReportQueuedMessage` wire format) | use cases, core |
| Outbound adapters | `adapters.github`, `adapters.ingest` | use cases' ports, core |
| Use cases | `application` (`TicketingService`, `IngestPort`, `ReportQueued`) | core |
| Integration core | `connector-core` Gradle module (retry, failure taxonomy, `TicketTarget`) | Kotlin stdlib only |

### The rules are tests

- **Python**: `import-linter` contracts in `services/ingest-api/pyproject.toml`, run by
  `lint-imports` before pytest in the Docker test stage and CI:
  1. layers `app > api > service > ports > domain`;
  2. domain, ports and use cases import no FastAPI, Pydantic, psycopg, aio-pika, PyJWT,
     adapters or config;
  3. adapters never import use cases, HTTP or the composition root;
  4. the HTTP layer never reaches storage or messaging directly.
- **Kotlin**: `connector-core` has no dependencies at all, so the compiler enforces it.
  Inside the Spring Boot app, `ArchitectureTest` (ArchUnit) checks the layer order, that
  `application` and `core` use no Spring, Jackson, Jakarta or RabbitMQ classes, and that
  adapters do not call each other.

Breaking a rule fails the build with the offending import chain in the message.

### SOLID, where it shows

| Principle | Example |
| --- | --- |
| Single responsibility | `RetryPolicy` (when to retry), `IdempotentTicketWriter` (create once), `GitHubTicketTarget` (talk to GitHub) are separate classes. `domain.py` holds state transitions; `service.py` orchestrates; adapters do I/O. |
| Open/closed | A Jira or ServiceNow target is a new `TicketTarget` implementation plus one bean; `connector-core` and `TicketingService` do not change. |
| Liskov substitution | Tests swap `InMemoryReportRepository` / `RecordingPublisher` and fake `TicketTarget` / `IngestPort` implementations for the real adapters, and the same suites pass. |
| Interface segregation | `ReportRepository` and `EventPublisher` cover only what the use cases call. Starting and stopping (`Lifecycle`) and readiness (`HealthIndicator`) are separate ports, used only by the composition root and `/readyz`. |
| Dependency inversion | `ReportService` depends on the `ReportRepository` / `EventPublisher` protocols, `TicketingService` on `IngestPort` and `TicketTarget`; the concrete classes are chosen in `app.py` and the Spring config. |

## Consequences

- Use cases run in plain unit tests with in-memory fakes, in milliseconds, with no Docker.
- Swapping an edge (GitHub to Jira, RabbitMQ to Kafka) touches one adapter and the
  composition root.
- Some mapping code exists only to keep layers apart: `api.py` maps Pydantic request models
  to the domain's `NewReport`, and `ReportQueuedMessage` maps the JSON event to the use
  case's `ReportQueued`. That duplication is deliberate.
- Pragmatic limits: the Python layers are modules in one package rather than separate
  distributions, and the React operator UI is a thin client (API module, data hook,
  presentational components) rather than a layered application.
