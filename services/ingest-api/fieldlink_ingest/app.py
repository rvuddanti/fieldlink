"""Application factory: wires adapters, the service and the routes."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI

from .api import router
from .auth import TokenVerifier
from .config import Settings
from .ports import EventPublisher, ReportRepository
from .service import ReportService

log = logging.getLogger(__name__)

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
    repository: ReportRepository | None = None,
    publisher: EventPublisher | None = None,
    verifier: TokenVerifier | None = None,
    run_outbox: bool = True,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if repository is None:
            from .adapters.postgres import PostgresReportRepository

            repo: ReportRepository = PostgresReportRepository(settings.database_url)
        else:
            repo = repository
        if publisher is None:
            from .adapters.rabbitmq import RabbitPublisher

            pub: EventPublisher = RabbitPublisher(settings.rabbitmq_url)
        else:
            pub = publisher

        await repo.start()
        await pub.start()
        app.state.repository = repo
        app.state.publisher = pub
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
