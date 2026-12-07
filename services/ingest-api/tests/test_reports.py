import asyncio
import json
import os
from datetime import timedelta
from pathlib import Path

import jsonschema

from fieldlink_ingest.domain import ReportStatus

from .conftest import bearer, report_body

CONTRACTS = Path(os.environ.get("CONTRACTS_DIR") or Path(__file__).resolve().parents[3] / "contracts")


def test_submit_stores_queues_and_publishes(client, publisher):
    response = client.post("/v1/reports", json=report_body(), headers=bearer())
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "queued"
    assert body["submitted_by"] == "device-sim"
    assert response.headers["location"] == f"/v1/reports/{body['id']}"
    assert [e["report_id"] for e in publisher.events] == [body["id"]]


def test_published_event_matches_contract(client, publisher):
    client.post("/v1/reports", json=report_body(), headers=bearer())
    schema = json.loads((CONTRACTS / "report-queued.v1.schema.json").read_text())
    jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(publisher.events[0])


def test_contract_sample_is_valid():
    schema = json.loads((CONTRACTS / "report-queued.v1.schema.json").read_text())
    sample = json.loads((CONTRACTS / "samples" / "report-queued.v1.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(sample)


def test_idempotency_key_replay_returns_same_report(client, publisher):
    headers = {**bearer(), "Idempotency-Key": "key-1"}
    first = client.post("/v1/reports", json=report_body(), headers=headers)
    second = client.post("/v1/reports", json=report_body(), headers=headers)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert len(publisher.events) == 1


def test_idempotency_key_with_different_body_is_409(client):
    headers = {**bearer(), "Idempotency-Key": "key-2"}
    client.post("/v1/reports", json=report_body(), headers=headers)
    response = client.post("/v1/reports", json=report_body(summary="Something else"), headers=headers)
    assert response.status_code == 409


def test_idempotency_keys_are_scoped_per_client(client):
    a = client.post("/v1/reports", json=report_body(), headers={**bearer(client_id="fleet-a"), "Idempotency-Key": "k"})
    b = client.post("/v1/reports", json=report_body(), headers={**bearer(client_id="fleet-b"), "Idempotency-Key": "k"})
    assert a.json()["id"] != b.json()["id"]


def test_invalid_payload_is_422(client):
    bad = report_body(severity="urgent", device_id="x", occurred_at="2026-12-07T09:15:00")
    response = client.post("/v1/reports", json=bad, headers=bearer())
    assert response.status_code == 422
    fields = {e["loc"][-1] for e in response.json()["detail"]}
    assert {"severity", "device_id", "occurred_at"} <= fields


def test_unknown_fields_are_rejected(client):
    response = client.post("/v1/reports", json=report_body(extra="nope"), headers=bearer())
    assert response.status_code == 422


def test_broker_outage_defers_publish_to_outbox(client, publisher, repository):
    publisher.failing = True
    response = client.post("/v1/reports", json=report_body(), headers=bearer())
    assert response.status_code == 201
    assert response.json()["status"] == "received"

    publisher.failing = False
    service = client.app.state.service
    published = asyncio.run(service.republish_pending(older_than=timedelta(seconds=0)))
    assert published == 1
    report_id = response.json()["id"]
    assert [e["report_id"] for e in publisher.events] == [report_id]
    stored = next(iter(repository.rows.values()))
    assert stored.status is ReportStatus.QUEUED


def test_device_reads_only_its_own_reports(client):
    created = client.post("/v1/reports", json=report_body(), headers=bearer(client_id="fleet-a")).json()
    own = client.get(f"/v1/reports/{created['id']}", headers=bearer(client_id="fleet-a"))
    other = client.get(f"/v1/reports/{created['id']}", headers=bearer(client_id="fleet-b"))
    assert own.status_code == 200
    assert other.status_code == 404


def test_operator_lists_and_filters(client):
    created = client.post("/v1/reports", json=report_body(), headers=bearer()).json()
    listed = client.get("/v1/reports?status=queued", headers=bearer(scope="reports:read", client_id="operator-cli"))
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [created["id"]]
    empty = client.get("/v1/reports?status=resolved", headers=bearer(scope="reports:read"))
    assert empty.json() == []


def test_unknown_report_is_404(client):
    response = client.get("/v1/reports/00000000-0000-0000-0000-000000000000", headers=bearer(scope="reports:read"))
    assert response.status_code == 404


def test_operator_ui_embeds_oidc_config(client):
    response = client.get("/ui")
    assert response.status_code == 200
    assert '"clientId": "operator-ui"' in response.text
    assert "__CONFIG__" not in response.text
