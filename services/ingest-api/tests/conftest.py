from __future__ import annotations

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from fieldlink_ingest.app import create_app
from fieldlink_ingest.auth import TokenVerifier
from fieldlink_ingest.config import Settings

from .fakes import InMemoryReportRepository, RecordingPublisher

ISSUER = "http://localhost:18080/realms/fieldlink"
AUDIENCE = "fieldlink-ingest"
WEBHOOK_SECRET = "test-webhook-secret"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(
    scope: str = "reports:write",
    client_id: str = "device-sim",
    audience: str | list[str] = AUDIENCE,
    issuer: str = ISSUER,
    expires_in: int = 300,
    signing_key=_KEY,
) -> str:
    now = int(time.time())
    claims = {
        "iss": issuer,
        "aud": audience,
        "azp": client_id,
        "sub": str(uuid.uuid4()),
        "scope": scope,
        "iat": now,
        "exp": now + expires_in,
    }
    return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "test"})


def bearer(**kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(**kwargs)}"}


@pytest.fixture
def other_key():
    return _OTHER_KEY


@pytest.fixture
def repository() -> InMemoryReportRepository:
    return InMemoryReportRepository()


@pytest.fixture
def publisher() -> RecordingPublisher:
    return RecordingPublisher()


@pytest.fixture
def client(repository, publisher):
    settings = Settings(
        database_url="unused",
        rabbitmq_url="unused",
        oidc_issuer=ISSUER,
        oidc_jwks_url="unused",
        oidc_audience=AUDIENCE,
        webhook_secret=WEBHOOK_SECRET,
    )
    verifier = TokenVerifier(ISSUER, AUDIENCE, key_resolver=lambda _token: _KEY.public_key())
    app = create_app(settings, repository=repository, publisher=publisher, verifier=verifier, run_outbox=False)
    with TestClient(app) as test_client:
        yield test_client


def report_body(**overrides) -> dict:
    body = {
        "device_id": "stb-00042",
        "firmware_version": "14.2.7",
        "category": "video",
        "severity": "high",
        "summary": "Playback stalls after HDMI resolution change",
        "details": "Decoder underflow after 3 s.",
        "attributes": {"operator": "op-uk-1"},
        "occurred_at": "2026-12-07T09:15:00Z",
    }
    body.update(overrides)
    return body
