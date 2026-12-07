"""Interfaces the application layer depends on. Adapters implement them.

Each interface serves one kind of caller:
- ReportRepository and EventPublisher: the use cases in service.py.
- Lifecycle: the composition root (app.py), which opens and closes adapters.
- HealthIndicator: the /readyz endpoint.
An adapter usually implements several of them; no caller sees more than it needs.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Protocol
from uuid import UUID

from .domain import Report, ReportStatus


class PublishError(Exception):
    pass


class ReportRepository(Protocol):
    async def insert(self, report: Report) -> bool:
        """Store a new report. False when (client_id, idempotency_key) already exists."""
        ...

    async def get(self, report_id: UUID) -> Report | None: ...

    async def get_by_idempotency_key(self, client_id: str, key: str) -> Report | None: ...

    async def find_by_ticket_url(self, url: str) -> Report | None: ...

    async def save(self, report: Report) -> None:
        """Persist status, ticket and error fields."""
        ...

    async def list(self, status: ReportStatus | None, limit: int) -> list[Report]: ...

    async def pending_publish(self, older_than: timedelta, limit: int) -> list[Report]: ...


class EventPublisher(Protocol):
    async def publish(self, event: dict) -> None:
        """Publish with broker confirmation. Raises PublishError on failure."""
        ...


class Lifecycle(Protocol):
    async def start(self) -> None: ...

    async def close(self) -> None: ...


class HealthIndicator(Protocol):
    async def is_ready(self) -> bool: ...
