# FieldLink

A small, production-shaped **integration hub**: simulated set-top boxes send diagnostic
reports to a **Python/FastAPI** API, a **Kotlin/Spring Boot** connector turns each report into
a **GitHub issue**, and closing the issue resolves the report through a **signed webhook**.
Every call is authenticated with **OAuth2 / OIDC tokens from Keycloak**, and the whole flow
is tested in CI with a **Postman collection run by Newman** and **Playwright** browser tests
against a **React + TypeScript** operator dashboard.

Everything runs locally in Docker at no cost. GitHub is replaced by a bundled mock unless
you point the connector at the real API.

```mermaid
flowchart LR
    dev["Device simulator<br/>(Python)"] -- "1 client credentials" --> kc["Keycloak<br/>OAuth2 / OIDC"]
    dev -- "2 POST /v1/reports + JWT" --> api["Ingest API<br/>(Python, FastAPI)"]
    api -. "JWKS" .-> kc
    api -- "store" --> pg[("PostgreSQL")]
    api -- "3 ReportQueued v1" --> mq[["RabbitMQ<br/>queue + DLQ"]]
    mq -- "4 consume" --> con["Connector<br/>(Kotlin, Spring Boot)"]
    con -- "5 create issue" --> gh["GitHub Issues API<br/>(or the mock)"]
    con -- "PUT ticket (JWT)" --> api
    gh -- "6 issues.closed webhook (HMAC)" --> api
    ui["Operator UI<br/>(React, TypeScript)"] -- "OIDC code + PKCE" --> kc
    ui -- "GET /v1/reports + JWT" --> api
```

## Screenshots

| Operator dashboard (React + TypeScript) | Report detail with its GitHub ticket |
| --- | --- |
| ![Dashboard: reports from simulated devices with status, severity and ticket links](docs/images/dashboard.png) | ![Detail panel: device, firmware, attributes and the linked issue](docs/images/report-detail.png) |
| **Keycloak sign-in (authorization code + PKCE)** | **GitHub mock: issues and signed webhook deliveries** |
| ![Keycloak login page for the fieldlink realm](docs/images/keycloak-login.png) | ![GitHub mock listing the issues the connector opened](docs/images/github-mock.png) |
| **API docs (OpenAPI, FastAPI)** | **RabbitMQ: work queue and dead-letter queue** |
| ![Swagger UI for the ingest API](docs/images/api-docs.png) | ![RabbitMQ management UI with reports.ticketing and its DLQ](docs/images/rabbitmq-queues.png) |

Playwright report from the end-to-end suite:

![Playwright HTML report: 8 passed](docs/images/playwright-report.png)

Regenerate them with `scripts/screenshots.sh` (Playwright drives the browser).

## What it demonstrates

| Area | Where |
| --- | --- |
| Clean Architecture (ports and adapters) and SOLID, enforced by tests | [ADR-004](docs/adr/004-clean-architecture.md); `import-linter` contracts in `services/ingest-api/pyproject.toml`; ArchUnit `ArchitectureTest.kt` |
| REST API design, JSON validation, OpenAPI | `services/ingest-api` (FastAPI + Pydantic; `/docs`) |
| OAuth2 client credentials, JWT validation (JWKS, `iss`, `aud`, `exp`), scopes | `fieldlink_ingest/auth.py`, `infra/keycloak/fieldlink-realm.json`, [ADR-002](docs/adr/002-oauth2-scopes.md) |
| OIDC authorisation code + PKCE in a single-page app | `web-ui/` (React 19, TypeScript, Vite, `oidc-client-ts`; served by nginx) |
| Token caching and renewal in a Java/Kotlin client | `connector/app/.../config/ConnectorConfig.kt` (Spring Security OAuth2 client) |
| Third-party API integration: rate limits, `Retry-After`, error mapping | `connector/app/.../adapters/github/GitHubTicketTarget.kt` |
| Reusable integration framework | `connector/core` (retry policy, failure taxonomy, `TicketTarget` contract) |
| Messaging: publisher confirms, outbox retry, dead-letter queue | [ADR-001](docs/adr/001-queue-between-ingest-and-connector.md) |
| Idempotency end to end | [ADR-003](docs/adr/003-idempotency.md) |
| Webhooks with HMAC-SHA256 signatures | `fieldlink_ingest/webhooks.py`, `services/github-mock` |
| Message contract shared across languages | `contracts/report-queued.v1.schema.json`, tested from Python and Kotlin |
| API testing with Postman / Newman | `postman/` |
| Browser end-to-end tests: sign-in, PKCE, report lifecycle | `e2e/` (Playwright, TypeScript) |

## Run it

Needs Docker with Compose. Works with the classic builder (no buildx). About 2 GB of RAM.

```bash
scripts/up.sh        # build images, start everything, wait until healthy (~2 min first time)
scripts/demo.sh      # 6 simulated devices send reports (one is replayed to show idempotency)
scripts/e2e.sh       # Newman (API) then Playwright (UI); `scripts/e2e.sh ui` for one of them
scripts/test.sh      # unit, contract and architecture tests (pytest + import-linter, JUnit + ArchUnit)
                     # and the UI type-check, all inside Docker
scripts/screenshots.sh  # regenerate docs/images with Playwright
scripts/down.sh      # stop (add --purge to delete data)
```

| Open | URL | Sign in |
| --- | --- | --- |
| Operator UI | http://localhost:18001 | `operator` / `operator` |
| API docs (Swagger) | http://localhost:18000/docs | Authorize with a token |
| GitHub mock | http://localhost:18090 | none; close an issue to fire the webhook |
| Keycloak admin | http://localhost:18080 | `admin` / `admin` |
| RabbitMQ | http://localhost:15673 | `fieldlink` / `fieldlink` |

Playwright writes an HTML report, plus a trace, screenshot and video for any failing test, to
`e2e/artifacts/`. Open the report with `npx playwright show-report e2e/artifacts/report`.

To work on the UI with hot reload, keep the stack running and start Vite on the host:
`cd web-ui && npm ci && npm run dev`, then open http://localhost:5173 (Keycloak already
allows that redirect URI).

On Windows with Docker Engine inside WSL 2, WSL stops the VM a few seconds after the last WSL
terminal closes, and the stack stops with it. Keep a WSL terminal open while you use it. The
containers restart on their own the next time WSL starts.

### Try it by hand

```bash
TOKEN=$(curl -s -u device-sim:device-sim-dev-secret -d grant_type=client_credentials \
  http://localhost:18080/realms/fieldlink/protocol/openid-connect/token | jq -r .access_token)

curl -s http://localhost:18000/v1/reports \
  -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: $(uuidgen)" -H "Content-Type: application/json" \
  -d '{"device_id":"stb-00042","firmware_version":"14.2.7","category":"video","severity":"high",
       "summary":"Playback stalls after HDMI resolution change","occurred_at":"2026-12-07T09:15:00Z"}'
```

Import `postman/fieldlink.postman_collection.json` and `postman/local.postman_environment.json`
into Postman to run the same checks from the desktop app.

## Report lifecycle

`received` → `queued` → `ticketed` → `resolved`, or `failed` with `last_error` when the
connector gives up (the message is then in `reports.ticketing.dlq`). Reopening the issue moves
the report back to `ticketed`.

The GitHub mock answers every 4th create with `429 Retry-After: 2`
(`MOCK_RATE_LIMIT_EVERY`), so the connector's back-off is visible in its logs. Set
`MOCK_FAIL_EVERY=2` to add 502s.

## Use real GitHub

1. Create a fine-grained personal access token with **Issues: read and write** on one repository.
2. In `.env` (copy `.env.example`): `FIELDLINK_GITHUB_API_URL=https://api.github.com`,
   `FIELDLINK_GITHUB_TOKEN=<token>`, `FIELDLINK_GITHUB_REPO=<owner>/<repo>`. The prefix keeps
   them apart from the `GITHUB_*` variables GitHub Actions sets on its runners.
3. To receive webhooks locally, forward them with a tunnel (for example `smee.io`) to
   `http://localhost:18000/v1/webhooks/github`, content type JSON, events "Issues", secret =
   `WEBHOOK_SECRET`.

The Postman ticketing steps expect the mock; the rest of the collection works against either.

## Layout

```
contracts/              ReportQueued v1 JSON Schema + sample (shared by Python and Kotlin)
infra/keycloak/         realm: clients, scopes, audience mappers, demo user
services/ingest-api/    FastAPI, ports and adapters: domain, ports, service (use cases),
                        adapters (Postgres, RabbitMQ), api (HTTP), app (composition root)
services/connector/     Gradle multi-module: core (framework-free) + app (Spring Boot:
                        application, adapters, messaging, config)
services/github-mock/   GitHub Issues API stand-in with fault injection and webhooks
services/device-sim/    OAuth2 client that sends reports
web-ui/                 operator dashboard: React + TypeScript (Vite), nginx proxy to the API
e2e/                    Playwright + TypeScript browser tests (and the screenshot script)
postman/                collection + docker/local environments
docs/adr/               design decisions
```

## Licence

MIT. Keycloak, Spring Boot (Apache-2.0), RabbitMQ (MPL-2.0) and PostgreSQL are used
unmodified under their own licences.
