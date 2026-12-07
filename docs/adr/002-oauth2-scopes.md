# ADR-002: OAuth2 client credentials and per-scope authorisation

Status: accepted

## Context

Three kinds of caller use the ingest API: devices (machines, no user), the connector
(machine) and operators (people in a browser). Each needs different rights.

## Decision

Keycloak is the authorisation server for realm `fieldlink`.

| Caller | Client | Grant | Scope |
| --- | --- | --- | --- |
| Device fleet | `device-sim` | client credentials | `reports:write` |
| Connector | `connector` | client credentials | `reports:sync` |
| Scripts, API tests | `operator-cli` | client credentials | `reports:read` |
| Operator UI | `operator-ui` (public) | authorisation code + PKCE (S256) | `reports:read` |

- Each scope adds the audience `fieldlink-ingest`. The API rejects tokens without it, so a
  token minted for another service cannot be replayed here.
- The API validates RS256 signatures against the realm JWKS (keys cached, refetched on an
  unknown `kid`), plus issuer, audience, expiry and required claims.
- 401 responses carry `WWW-Authenticate: Bearer error="invalid_token"`; a valid token without
  the scope gets 403 with `error="insufficient_scope"` (RFC 6750).
- The submitter of a report is taken from the token's `azp`, never from the request body. A
  device token can read only the reports its own client submitted.
- `KC_HOSTNAME` pins the issuer to `http://localhost:18080/realms/fieldlink`, so tokens
  requested inside the compose network and from the host validate the same way.
- The connector uses Spring Security's OAuth2 client (`AuthorizedClientServiceOAuth2AuthorizedClientManager`)
  to cache its token and renew it before expiry. A 401 from the API evicts the cached token.

## Consequences

- No shared API keys between services; rotating a client secret is a Keycloak change.
- SAML is not used here. Keycloak can broker a SAML identity provider into the realm, so
  operators from a SAML-only company would sign in without any API change.
