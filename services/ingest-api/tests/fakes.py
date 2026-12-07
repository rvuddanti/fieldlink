"""In-memory adapters for tests."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fieldlink_ingest.domain import Report, ReportStatus
from fieldlink_ingest.ports import PublishError


class InMemoryReportRepository:
    def __init__(self) -> None:
        self.rows: dict[UUID, Report] = {}

    async def start(self) -> None: ...

    async def close(self) -> None: ...

    async def is_ready(self) -> bool:
        return True

    async def insert(self, report: Report) -> bool:
        if report.idempotency_key and any(
            r.client_id == report.client_id and r.idempotency_key == report.idempotency_key for r in self.rows.values()
        ):
            return False
        self.rows[report.id] = copy.deepcopy(report)
        return True

    async def get(self, report_id: UUID) -> Report | None:
        row = self.rows.get(report_id)
        return copy.deepcopy(row) if row else None

    async def get_by_idempotency_key(self, client_id: str, key: str) -> Report | None:
        for r in self.rows.values():
            if r.client_id == client_id and r.idempotency_key == key:
                return copy.deepcopy(r)
        return None

    async def find_by_ticket_url(self, url: str) -> Report | None:
        for r in self.rows.values():
            if r.ticket_url == url:
                return copy.deepcopy(r)
        return None

    async def save(self, report: Report) -> None:
        report.updated_at = datetime.now(timezone.utc)
        self.rows[report.id] = copy.deepcopy(report)

    async def list(self, status: ReportStatus | None, limit: int) -> list[Report]:
        rows = [r for r in self.rows.values() if status is None or r.status is status]
        rows.sort(key=lambda r: r.created_at, reverse=True)
        return [copy.deepcopy(r) for r in rows[:limit]]

    async def pending_publish(self, older_than: timedelta, limit: int) -> list[Report]:
        cutoff = datetime.now(timezone.utc) - older_than
        rows = [r for r in self.rows.values() if r.status is ReportStatus.RECEIVED and r.updated_at <= cutoff]
        return [copy.deepcopy(r) for r in rows[:limit]]


class RecordingPublisher:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.failing = False

    async def start(self) -> None: ...

    async def close(self) -> None: ...

    async def is_ready(self) -> bool:
        return not self.failing

    async def publish(self, event: dict) -> None:
        if self.failing:
            raise PublishError("broker unavailable")
        self.events.append(event)
