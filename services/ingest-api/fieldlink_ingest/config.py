import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"environment variable {name} is required")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str
    rabbitmq_url: str
    oidc_issuer: str
    oidc_jwks_url: str
    oidc_audience: str
    webhook_secret: str
    ui_client_id: str = "operator-ui"
    public_base_url: str = "http://localhost:18000"
    outbox_interval_seconds: float = 5.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=_required("DATABASE_URL"),
            rabbitmq_url=_required("RABBITMQ_URL"),
            oidc_issuer=_required("OIDC_ISSUER"),
            oidc_jwks_url=_required("OIDC_JWKS_URL"),
            oidc_audience=os.environ.get("OIDC_AUDIENCE", "fieldlink-ingest"),
            webhook_secret=_required("WEBHOOK_SECRET"),
            ui_client_id=os.environ.get("UI_CLIENT_ID", "operator-ui"),
            public_base_url=os.environ.get("PUBLIC_BASE_URL", "http://localhost:18000"),
            outbox_interval_seconds=float(os.environ.get("OUTBOX_INTERVAL_SECONDS", "5")),
        )
