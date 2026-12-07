"""PostgreSQL report store (psycopg 3, async pool)."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from ..domain import Category, Report, ReportStatus, Severity

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id               uuid PRIMARY KEY,
    client_id        text        NOT NULL,
    idempotency_key  text,
    request_hash     text        NOT NULL,
    device_id        text        NOT NULL,
    firmware_version text        NOT NULL,
    category         text        NOT NULL,
    severity         text        NOT NULL,
    summary          text        NOT NULL,
    details          text        NOT NULL DEFAULT '',
    attributes       jsonb       NOT NULL DEFAULT '{}',
    occurred_at      timestamptz NOT NULL,
    status           text        NOT NULL,
    ticket_number    integer,
    ticket_url       text,
    last_error       text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (client_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS reports_status_updated_idx ON reports (status, updated_at);
CREATE INDEX IF NOT EXISTS reports_ticket_url_idx ON reports (ticket_url);
"""

_COLUMNS = (
    "id, client_id, idempotency_key, request_hash, device_id, firmware_version, category, severity, "
    "summary, details, attributes, occurred_at, status, ticket_number, ticket_url, last_error, "
    "created_at, updated_at"
)


def _to_report(row: dict) -> Report:
    return Report(
        id=row["id"],
        client_id=row["client_id"],
        idempotency_key=row["idempotency_key"],
        request_hash=row["request_hash"],
        device_id=row["device_id"],
        firmware_version=row["firmware_version"],
        category=Category(row["category"]),
        severity=Severity(row["severity"]),
        summary=row["summary"],
        details=row["details"],
        attributes=row["attributes"] or {},
        occurred_at=row["occurred_at"],
        status=ReportStatus(row["status"]),
        ticket_number=row["ticket_number"],
        ticket_url=row["ticket_url"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class PostgresReportRepository:
    """Implements ReportRepository, Lifecycle and HealthIndicator (ports.py)."""

    def __init__(self, conninfo: str) -> None:
        self._pool = AsyncConnectionPool(conninfo, min_size=1, max_size=5, open=False, kwargs={"row_factory": dict_row})

    async def start(self) -> None:
        await self._pool.open(wait=True, timeout=30)
        async with self._pool.connection() as conn:
            await conn.execute(SCHEMA)

    async def close(self) -> None:
        await self._pool.close()

    async def is_ready(self) -> bool:
        try:
            async with self._pool.connection(timeout=2) as conn:
                await conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    async def insert(self, report: Report) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"""
                INSERT INTO reports ({_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (client_id, idempotency_key) DO NOTHING
                RETURNING id
                """,
                (
                    report.id, report.client_id, report.idempotency_key, report.request_hash,
                    report.device_id, report.firmware_version, str(report.category), str(report.severity),
                    report.summary, report.details, Jsonb(report.attributes), report.occurred_at,
                    str(report.status), report.ticket_number, report.ticket_url, report.last_error,
                    report.created_at, report.updated_at,
                ),
            )
            return await cur.fetchone() is not None

    async def _one(self, where: str, params: tuple) -> Report | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(f"SELECT {_COLUMNS} FROM reports WHERE {where}", params)
            row = await cur.fetchone()
            return _to_report(row) if row else None

    async def get(self, report_id: UUID) -> Report | None:
        return await self._one("id = %s", (report_id,))

    async def get_by_idempotency_key(self, client_id: str, key: str) -> Report | None:
        return await self._one("client_id = %s AND idempotency_key = %s", (client_id, key))

    async def find_by_ticket_url(self, url: str) -> Report | None:
        return await self._one("ticket_url = %s ORDER BY created_at LIMIT 1", (url,))

    async def save(self, report: Report) -> None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                UPDATE reports
                   SET status = %s, ticket_number = %s, ticket_url = %s, last_error = %s, updated_at = now()
                 WHERE id = %s
                RETURNING updated_at
                """,
                (str(report.status), report.ticket_number, report.ticket_url, report.last_error, report.id),
            )
            row = await cur.fetchone()
            if row:
                report.updated_at = row["updated_at"]

    async def list(self, status: ReportStatus | None, limit: int) -> list[Report]:
        async with self._pool.connection() as conn:
            if status is None:
                cur = await conn.execute(
                    f"SELECT {_COLUMNS} FROM reports ORDER BY created_at DESC LIMIT %s", (limit,)
                )
            else:
                cur = await conn.execute(
                    f"SELECT {_COLUMNS} FROM reports WHERE status = %s ORDER BY created_at DESC LIMIT %s",
                    (str(status), limit),
                )
            return [_to_report(row) for row in await cur.fetchall()]

    async def pending_publish(self, older_than: timedelta, limit: int) -> list[Report]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"""
                SELECT {_COLUMNS} FROM reports
                 WHERE status = %s AND updated_at < now() - %s
                 ORDER BY created_at
                 LIMIT %s
                """,
                (str(ReportStatus.RECEIVED), older_than, limit),
            )
            return [_to_report(row) for row in await cur.fetchall()]
