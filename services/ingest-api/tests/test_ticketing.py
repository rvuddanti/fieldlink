import json

from fieldlink_ingest.webhooks import sign

from .conftest import WEBHOOK_SECRET, bearer, report_body

SYNC = {"scope": "reports:sync", "client_id": "connector"}
ISSUE_URL = "http://localhost:18090/acme/reports/issues/7"


def _create(client) -> str:
    return client.post("/v1/reports", json=report_body(), headers=bearer()).json()["id"]


def _ticket(client, report_id: str, **body):
    return client.put(f"/v1/reports/{report_id}/ticket", json=body, headers=bearer(**SYNC))


def _webhook(client, payload: dict, event: str = "issues", secret: str = WEBHOOK_SECRET):
    raw = json.dumps(payload).encode()
    headers = {"X-GitHub-Event": event, "X-Hub-Signature-256": sign(secret, raw), "Content-Type": "application/json"}
    return client.post("/v1/webhooks/github", content=raw, headers=headers)


def test_connector_records_ticket(client):
    report_id = _create(client)
    response = _ticket(client, report_id, outcome="created", ticket_number=7, ticket_url=ISSUE_URL)
    assert response.status_code == 200
    assert response.json()["status"] == "ticketed"
    assert response.json()["ticket_number"] == 7


def test_ticket_update_needs_sync_scope(client):
    report_id = _create(client)
    response = client.put(
        f"/v1/reports/{report_id}/ticket",
        json={"outcome": "created", "ticket_number": 7, "ticket_url": ISSUE_URL},
        headers=bearer(scope="reports:write"),
    )
    assert response.status_code == 403


def test_ticket_update_validates_outcome_fields(client):
    report_id = _create(client)
    assert _ticket(client, report_id, outcome="created").status_code == 422
    assert _ticket(client, report_id, outcome="failed").status_code == 422


def test_late_failure_does_not_hide_existing_ticket(client):
    report_id = _create(client)
    _ticket(client, report_id, outcome="created", ticket_number=7, ticket_url=ISSUE_URL)
    response = _ticket(client, report_id, outcome="failed", error="timeout")
    assert response.json()["status"] == "ticketed"


def test_failure_is_recorded_before_any_ticket(client):
    report_id = _create(client)
    response = _ticket(client, report_id, outcome="failed", error="GitHub returned 422")
    assert response.json()["status"] == "failed"
    assert response.json()["last_error"] == "GitHub returned 422"


def test_closed_issue_webhook_resolves_report_and_reopen_reverts(client):
    report_id = _create(client)
    _ticket(client, report_id, outcome="created", ticket_number=7, ticket_url=ISSUE_URL)

    closed = _webhook(client, {"action": "closed", "issue": {"number": 7, "html_url": ISSUE_URL}})
    assert closed.status_code == 200
    assert closed.json() == {"report_id": report_id, "status": "resolved"}

    reopened = _webhook(client, {"action": "reopened", "issue": {"number": 7, "html_url": ISSUE_URL}})
    assert reopened.json()["status"] == "ticketed"


def test_redelivered_ticket_does_not_reopen_resolved_report(client):
    report_id = _create(client)
    _ticket(client, report_id, outcome="created", ticket_number=7, ticket_url=ISSUE_URL)
    _webhook(client, {"action": "closed", "issue": {"number": 7, "html_url": ISSUE_URL}})
    response = _ticket(client, report_id, outcome="created", ticket_number=7, ticket_url=ISSUE_URL)
    assert response.json()["status"] == "resolved"


def test_webhook_with_bad_signature_is_401(client):
    response = _webhook(client, {"action": "closed", "issue": {"html_url": ISSUE_URL}}, secret="wrong")
    assert response.status_code == 401


def test_webhook_without_signature_is_401(client):
    response = client.post("/v1/webhooks/github", json={"action": "closed"}, headers={"X-GitHub-Event": "issues"})
    assert response.status_code == 401


def test_webhook_ping_and_unknown_issue(client):
    assert _webhook(client, {"zen": "hi"}, event="ping").status_code == 200
    unknown = _webhook(client, {"action": "closed", "issue": {"html_url": "http://elsewhere/1"}})
    assert unknown.status_code == 202
