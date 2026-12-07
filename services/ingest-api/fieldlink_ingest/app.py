"""Composition root: the only module that knows which adapters implement which ports.

It creates the adapters, starts and stops them, hands the use cases only the ports they need,
and gives /readyz only the health indicators.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Protocol

from fastapi import FastAPI

from .api import router
from .auth import TokenVerifier
from .config import Settings
from .ports import EventPublisher, HealthIndicator, Lifecycle, ReportRepository
from .service import ReportService

log = logging.getLogger(__name__)


class ManagedRepository(ReportRepository, Lifecycle, HealthIndicator, Protocol):
    """What this module needs from a repository adapter: every port it implements."""


class ManagedPublisher(EventPublisher, Lifecycle, HealthIndicator, Protocol):
    """What this module needs from a publisher adapter: every port it implements."""

DESCRIPTION = """
Devices submit diagnostic reports here. Each report is stored, queued on RabbitMQ and turned
into a ticket by the connector. Ticket state flows back through `PUT /v1/reports/{id}/ticket`
(connector) and the signed GitHub webhook.

Authentication: OAuth2 bearer tokens from the Keycloak realm `fieldlink`.
Scopes: `reports:write` (devices), `reports:read` (operators), `reports:sync` (connector).
"""


async def _outbox_loop(service: ReportService, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            published = await service.republish_pending(older_than=timedelta(seconds=interval))
            if published:
                log.info("outbox republished %d report(s)", published)
        except Exception:
            log.exception("outbox pass failed")


def create_app(
    settings: Settings,
    *,
    repository: ManagedRepository | None = None,
    publisher: ManagedPublisher | None = None,
    verifier: TokenVerifier | None = None,
    run_outbox: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if repository is None:
            from .adapters.postgres import PostgresReportRepository

            repo: ManagedRepository = PostgresReportRepository(settings.database_url)
        else:
            repo = repository
        if publisher is None:
            from .adapters.rabbitmq import RabbitPublisher

            pub: ManagedPublisher = RabbitPublisher(settings.rabbitmq_url)
        else:
            pub = publisher

        await repo.start()
        await pub.start()
        health: dict[str, HealthIndicator] = {"database": repo, "broker": pub}
        app.state.health = health
        app.state.service = ReportService(repo, pub)
        task = asyncio.create_task(_outbox_loop(app.state.service, settings.outbox_interval_seconds)) if run_outbox else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            await pub.close()
            await repo.close()

    app = FastAPI(title="FieldLink Ingest API", version="0.1.0", description=DESCRIPTION, lifespan=lifespan)
    app.state.settings = settings
    app.state.verifier = verifier or TokenVerifier.from_jwks_url(
        settings.oidc_jwks_url, settings.oidc_issuer, settings.oidc_audience
    )
    app.include_router(router)
    return app
