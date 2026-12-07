"""OAuth2 bearer-token validation against the Keycloak realm's JWKS."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import jwt

SCOPE_WRITE = "reports:write"
SCOPE_READ = "reports:read"
SCOPE_SYNC = "reports:sync"


@dataclass(frozen=True)
class Principal:
    client_id: str  # the OAuth2 client (azp): device-sim, connector, operator-ui, ...
    subject: str
    scopes: frozenset[str]
    username: str | None = None


class AuthError(Exception):
    def __init__(self, description: str) -> None:
        super().__init__(description)
        self.description = description


KeyResolver = Callable[[str], Any]


class TokenVerifier:
    """Checks signature (RS256 via JWKS), issuer, audience, expiry and reads scopes."""

    def __init__(self, issuer: str, audience: str, key_resolver: KeyResolver, leeway_seconds: int = 30) -> None:
        self._issuer = issuer
        self._audience = audience
        self._resolve_key = key_resolver
        self._leeway = leeway_seconds

    @classmethod
    def from_jwks_url(cls, jwks_url: str, issuer: str, audience: str) -> "TokenVerifier":
        # Keys are cached; an unknown kid triggers a refetch, which covers key rotation.
        client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
        return cls(issuer, audience, lambda token: client.get_signing_key_from_jwt(token).key)

    def verify(self, token: str) -> Principal:
        try:
            key = self._resolve_key(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "iat", "iss", "aud"]},
            )
        except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
            raise AuthError(_safe(str(exc))) from exc

        client_id = claims.get("azp") or claims.get("client_id")
        if not client_id:
            raise AuthError("token has no azp claim")
        return Principal(
            client_id=client_id,
            subject=claims.get("sub") or client_id,
            scopes=frozenset(str(claims.get("scope", "")).split()),
            username=claims.get("preferred_username"),
        )


def _safe(text: str) -> str:
    """Keep error text usable inside a WWW-Authenticate header."""
    return "".join(ch for ch in text if ch.isprintable() and ch not in '"\\')[:120] or "invalid token"
