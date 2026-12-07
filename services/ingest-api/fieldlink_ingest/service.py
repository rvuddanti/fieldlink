"""Use cases. Depends only on the domain and the ports."""

from __future__ import annotations

import logging
from datetime import timedelta
from uuid import UUID

from .domain import IdempotencyConflict, NewReport, Report, ReportNotFound, ReportStatus
from .ports import EventPublisher, PublishError, ReportRepository

log = logging.getLogger(__name__)


class ReportService:
    def __init__(self, repository: ReportRepository, publisher: EventPublisher) -> None:
        self._repo = repository
        self._publisher = publisher

    async def submit(self, client_id: str, new: NewReport, idempotency_key: str | None) -> tuple[Report, bool]:
        """Store a report and queue it. Returns (report, created)."""
        if idempotency_key:
            existing = await self._replay(client_id, new, idempotency_key)
            if existing:
                return existing, False

        report = Report.receive(client_id, new, idempotency_key)
        if not await self._repo.insert(report):
            # Lost a race with a concurrent request carrying the same key.
            existing = await self._replay(client_id, new, idempotency_key or "")
            if existing:
                return existing, False
            raise RuntimeError("insert conflict without an existing report")

        await self._publish(report)
        return report, True

    async def _replay(self, client_id: str, new: NewReport, key: str) -> Report | None:
        existing = await self._repo.get_by_idempotency_key(client_id, key)
        if existing and existing.request_hash != new.fingerprint():
            raise IdempotencyConflict(key)
        return existing

    async def _publish(self, report: Report) -> None:
        # Stored first, published second: if the broker is down the report stays
        # RECEIVED and the outbox loop publishes it later (at-least-once).
        try:
            await self._publisher.publish(report.to_event())
        except PublishError as exc:
            log.warning("publish deferred for report %s: %s", report.id, exc)
            return
        if report.mark_queued():
            await self._repo.save(report)

    async def republish_pending(self, older_than: timedelta, limit: int = 100) -> int:
        pending = await self._repo.pending_publish(older_than, limit)
        for report in pending:
            await self._publish(report)
        return sum(1 for r in pending if r.status is ReportStatus.QUEUED)

    async def get(self, report_id: UUID) -> Report:
        report = await self._repo.get(report_id)
        if report is None:
            raise ReportNotFound(str(report_id))
        return report

    async def list(self, status: ReportStatus | None, limit: int) -> list[Report]:
        return await self._repo.list(status, limit)

    async def record_ticket(self, report_id: UUID, number: int, url: str) -> Report:
        report = await self.get(report_id)
        if report.record_ticket(number, url):
            await self._repo.save(report)
        return report

    async def record_failure(self, report_id: UUID, error: str) -> Report:
        report = await self.get(report_id)
        if report.record_failure(error):
            await self._repo.save(report)
        return report

    async def apply_issue_event(self, action: str, issue_url: str) -> Report | None:
        report = await self._repo.find_by_ticket_url(issue_url)
        if report is None:
            return None
        if report.apply_issue_action(action):
            await self._repo.save(report)
        return report
