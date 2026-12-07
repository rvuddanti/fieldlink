"""Report model and its status rules. No I/O here."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

EVENT_SCHEMA = "fieldlink.report-queued.v1"


class ReportStatus(StrEnum):
    RECEIVED = "received"  # stored, not yet on the queue
    QUEUED = "queued"  # on the queue, waiting for the connector
    TICKETED = "ticketed"  # an issue exists in the ticketing system
    RESOLVED = "resolved"  # the issue was closed
    FAILED = "failed"  # the connector gave up; see last_error


class Category(StrEnum):
    CRASH = "crash"
    NETWORK = "network"
    VIDEO = "video"
    REMOTE = "remote"
    UPDATE = "update"
    OTHER = "other"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReportNotFound(Exception):
    pass


class IdempotencyConflict(Exception):
    """The Idempotency-Key was already used by this client with a different request body."""


@dataclass(frozen=True)
class NewReport:
    device_id: str
    firmware_version: str
    category: Category
    severity: Severity
    summary: str
    details: str
    attributes: dict[str, str]
    occurred_at: datetime

    def fingerprint(self) -> str:
        canonical = json.dumps(
            {
                "device_id": self.device_id,
                "firmware_version": self.firmware_version,
                "category": str(self.category),
                "severity": str(self.severity),
                "summary": self.summary,
                "details": self.details,
                "attributes": self.attributes,
                "occurred_at": self.occurred_at.astimezone(timezone.utc).isoformat(),
            },
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class Report:
    id: UUID
    client_id: str
    idempotency_key: str | None
    request_hash: str
    device_id: str
    firmware_version: str
    category: Category
    severity: Severity
    summary: str
    details: str
    attributes: dict[str, str]
    occurred_at: datetime
    status: ReportStatus
    ticket_number: int | None = None
    ticket_url: str | None = None
    last_error: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def receive(cls, client_id: str, new: NewReport, idempotency_key: str | None) -> Report:
        return cls(
            id=uuid4(),
            client_id=client_id,
            idempotency_key=idempotency_key,
            request_hash=new.fingerprint(),
            device_id=new.device_id,
            firmware_version=new.firmware_version,
            category=new.category,
            severity=new.severity,
            summary=new.summary,
            details=new.details,
            attributes=dict(new.attributes),
            occurred_at=new.occurred_at,
            status=ReportStatus.RECEIVED,
        )

    def to_event(self) -> dict:
        """The ReportQueued v1 message (contracts/report-queued.v1.schema.json)."""
        return {
            "schema": EVENT_SCHEMA,
            "report_id": str(self.id),
            "device_id": self.device_id,
            "firmware_version": self.firmware_version,
            "category": str(self.category),
            "severity": str(self.severity),
            "summary": self.summary,
            "details": self.details,
            "attributes": dict(self.attributes),
            "occurred_at": self.occurred_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "submitted_by": self.client_id,
        }

    # ---- status rules: every transition is safe to apply twice

    def mark_queued(self) -> bool:
        if self.status is ReportStatus.RECEIVED:
            self.status = ReportStatus.QUEUED
            return True
        return False

    def record_ticket(self, number: int, url: str) -> bool:
        if self.status is ReportStatus.RESOLVED and self.ticket_url == url:
            return False  # a late redelivery must not reopen a resolved report
        changed = (self.status, self.ticket_number, self.ticket_url) != (ReportStatus.TICKETED, number, url)
        self.status = ReportStatus.TICKETED
        self.ticket_number = number
        self.ticket_url = url
        self.last_error = None
        return changed

    def record_failure(self, error: str) -> bool:
        if self.status in (ReportStatus.TICKETED, ReportStatus.RESOLVED):
            return False  # a ticket exists; a stale failure must not hide it
        self.status = ReportStatus.FAILED
        self.last_error = error[:500]
        return True

    def apply_issue_action(self, action: str) -> bool:
        if action == "closed" and self.status is ReportStatus.TICKETED:
            self.status = ReportStatus.RESOLVED
            return True
        if action == "reopened" and self.status is ReportStatus.RESOLVED:
            self.status = ReportStatus.TICKETED
            return True
        return False
