"""HTTP layer: request/response schemas, auth dependencies and routes."""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from .auth import SCOPE_READ, SCOPE_SYNC, SCOPE_WRITE, AuthError, Principal
from .domain import Category, IdempotencyConflict, NewReport, Report, ReportNotFound, ReportStatus, Severity
from .service import ReportService
from .webhooks import verify_signature

router = APIRouter()
bearer = HTTPBearer(auto_error=False, description="Access token from the Keycloak realm `fieldlink`")


# --------------------------------------------------------------------------- schemas


class ReportIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "device_id": "stb-00042",
                "firmware_version": "14.2.7",
                "category": "video",
                "severity": "high",
                "summary": "Playback stalls after HDMI resolution change",
                "details": "Decoder underflow 3 s after switching 2160p to 1080p.",
                "attributes": {"operator": "op-uk-1"},
                "occurred_at": "2026-12-07T09:15:00Z",
            }
        },
    )

    device_id: str = Field(pattern=r"^[A-Za-z0-9._:-]{3,64}$")
    firmware_version: str = Field(min_length=1, max_length=64)
    category: Category
    severity: Severity
    summary: str = Field(min_length=3, max_length=200)
    details: str = Field(default="", max_length=10_000)
    attributes: dict[str, str] = Field(default_factory=dict)
    occurred_at: AwareDatetime

    @field_validator("attributes")
    @classmethod
    def _limit_attributes(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 20:
            raise ValueError("at most 20 attributes")
        if any(len(k) > 64 or len(v) > 256 for k, v in value.items()):
            raise ValueError("attribute keys are limited to 64 characters and values to 256")
        return value

    def to_new_report(self) -> NewReport:
        return NewReport(**self.model_dump())


class ReportOut(BaseModel):
    id: UUID
    device_id: str
    firmware_version: str
    category: Category
    severity: Severity
    summary: str
    details: str
    attributes: dict[str, str]
    occurred_at: datetime
    status: ReportStatus
    ticket_number: int | None
    ticket_url: str | None
    last_error: str | None
    submitted_by: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, r: Report) -> "ReportOut":
        return cls(
            id=r.id, device_id=r.device_id, firmware_version=r.firmware_version, category=r.category,
            severity=r.severity, summary=r.summary, details=r.details, attributes=r.attributes,
            occurred_at=r.occurred_at, status=r.status, ticket_number=r.ticket_number, ticket_url=r.ticket_url,
            last_error=r.last_error, submitted_by=r.client_id, created_at=r.created_at, updated_at=r.updated_at,
        )


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["created", "failed"]
    ticket_number: int | None = Field(default=None, ge=1)
    ticket_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://")
    error: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _fields_match_outcome(self) -> "TicketUpdate":
        if self.outcome == "created" and (self.ticket_number is None or self.ticket_url is None):
            raise ValueError("outcome 'created' needs ticket_number and ticket_url")
        if self.outcome == "failed" and not self.error:
            raise ValueError("outcome 'failed' needs error")
        return self


# --------------------------------------------------------------------------- auth

def _www_authenticate(error: str | None = None, description: str | None = None, scope: str | None = None) -> str:
    parts = ['Bearer realm="fieldlink"']
    if error:
        parts.append(f'error="{error}"')
    if description:
        parts.append(f'error_description="{description}"')
    if scope:
        parts.append(f'scope="{scope}"')
    return ", ".join(parts)


def current_principal(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Principal:
    # A plain def: FastAPI runs it in a worker thread, so a JWKS fetch never blocks the event loop.
    if credentials is None:
        raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": _www_authenticate()})
    try:
        return request.app.state.verifier.verify(credentials.credentials)
    except AuthError as exc:
        raise HTTPException(
            401,
            f"invalid token: {exc.description}",
            headers={"WWW-Authenticate": _www_authenticate("invalid_token", exc.description)},
        ) from exc


def require_scope(*scopes: str):
    def dependency(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if principal.scopes.isdisjoint(scopes):
            raise HTTPException(
                403,
                f"token lacks scope {' or '.join(scopes)}",
                headers={"WWW-Authenticate": _www_authenticate("insufficient_scope", scope=" ".join(scopes))},
            )
        return principal

    return dependency


def service_of(request: Request) -> ReportService:
    return request.app.state.service


Service = Annotated[ReportService, Depends(service_of)]


# --------------------------------------------------------------------------- reports


@router.post(
    "/v1/reports",
    status_code=201,
    response_model=ReportOut,
    tags=["reports"],
    summary="Submit a diagnostic report",
    responses={
        200: {"description": "Replay of an earlier request with the same Idempotency-Key", "model": ReportOut},
        409: {"description": "Idempotency-Key reused with a different body"},
    },
)
async def submit_report(
    body: ReportIn,
    response: Response,
    service: Service,
    principal: Annotated[Principal, Depends(require_scope(SCOPE_WRITE))],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=128)] = None,
) -> ReportOut:
    try:
        report, created = await service.submit(principal.client_id, body.to_new_report(), idempotency_key)
    except IdempotencyConflict:
        raise HTTPException(409, "Idempotency-Key was already used with a different request body")
    response.status_code = 201 if created else 200
    response.headers["Location"] = f"/v1/reports/{report.id}"
    return ReportOut.of(report)


@router.get("/v1/reports", response_model=list[ReportOut], tags=["reports"], summary="List reports, newest first")
async def list_reports(
    service: Service,
    _: Annotated[Principal, Depends(require_scope(SCOPE_READ))],
    status: ReportStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ReportOut]:
    return [ReportOut.of(r) for r in await service.list(status, limit)]


@router.get("/v1/reports/{report_id}", response_model=ReportOut, tags=["reports"], summary="Get one report")
async def get_report(
    report_id: UUID, service: Service, principal: Annotated[Principal, Depends(current_principal)]
) -> ReportOut:
    can_read_all = not principal.scopes.isdisjoint({SCOPE_READ, SCOPE_SYNC})
    if not can_read_all and SCOPE_WRITE not in principal.scopes:
        raise HTTPException(
            403,
            "token lacks scope reports:read",
            headers={"WWW-Authenticate": _www_authenticate("insufficient_scope", scope=SCOPE_READ)},
        )
    try:
        report = await service.get(report_id)
    except ReportNotFound:
        raise HTTPException(404, "report not found")
    if not can_read_all and report.client_id != principal.client_id:
        raise HTTPException(404, "report not found")  # a device sees only its own reports
    return ReportOut.of(report)


@router.put(
    "/v1/reports/{report_id}/ticket",
    response_model=ReportOut,
    tags=["connector"],
    summary="Record the ticketing outcome for a report",
)
async def record_ticket(
    report_id: UUID,
    body: TicketUpdate,
    service: Service,
    _: Annotated[Principal, Depends(require_scope(SCOPE_SYNC))],
) -> ReportOut:
    try:
        if body.outcome == "created":
            report = await service.record_ticket(report_id, body.ticket_number, body.ticket_url)
        else:
            report = await service.record_failure(report_id, body.error)
    except ReportNotFound:
        raise HTTPException(404, "report not found")
    return ReportOut.of(report)


# --------------------------------------------------------------------------- webhook


@router.post(
    "/v1/webhooks/github",
    tags=["webhooks"],
    summary="GitHub issue events (HMAC-signed)",
    responses={202: {"description": "Valid but ignored"}, 401: {"description": "Bad signature"}},
)
async def github_webhook(
    request: Request,
    service: Service,
    x_github_event: Annotated[str | None, Header()] = None,
    x_hub_signature_256: Annotated[str | None, Header()] = None,
):
    body = await request.body()
    if not verify_signature(request.app.state.settings.webhook_secret, body, x_hub_signature_256):
        raise HTTPException(401, "invalid webhook signature")
    if x_github_event == "ping":
        return {"ok": True}
    if x_github_event != "issues":
        return JSONResponse({"ignored": f"event {x_github_event}"}, status_code=202)
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(400, "body is not JSON")
    action = payload.get("action")
    issue_url = (payload.get("issue") or {}).get("html_url")
    if action not in ("closed", "reopened") or not issue_url:
        return JSONResponse({"ignored": f"action {action}"}, status_code=202)
    report = await service.apply_issue_event(action, issue_url)
    if report is None:
        return JSONResponse({"ignored": "no report for this issue"}, status_code=202)
    return {"report_id": str(report.id), "status": report.status}


# --------------------------------------------------------------------------- ops + UI


@router.get("/healthz", tags=["ops"], include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@router.get("/readyz", tags=["ops"], include_in_schema=False)
async def readyz(request: Request):
    db = await request.app.state.repository.ping()
    broker = request.app.state.publisher.is_ready()
    body = {"database": db, "broker": broker}
    return JSONResponse(body, status_code=200 if db and broker else 503)


@router.get("/ui", response_class=HTMLResponse, include_in_schema=False)
async def operator_ui(request: Request) -> HTMLResponse:
    settings = request.app.state.settings
    config = {
        "issuer": settings.oidc_issuer,
        "clientId": settings.ui_client_id,
        "redirectUri": f"{settings.public_base_url}/ui",
    }
    page = resources.files("fieldlink_ingest").joinpath("static/ui.html").read_text(encoding="utf-8")
    # The config is JSON inside a <script>; "<" is escaped so it cannot close the tag.
    return HTMLResponse(page.replace("__CONFIG__", json.dumps(config).replace("<", "\\u003c")))
