from .conftest import ISSUER, bearer, report_body


def test_missing_token_is_401_with_bearer_challenge(client):
    response = client.post("/v1/reports", json=report_body())
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


def test_expired_token_is_rejected(client):
    response = client.post("/v1/reports", json=report_body(), headers=bearer(expires_in=-120))
    assert response.status_code == 401
    assert 'error="invalid_token"' in response.headers["www-authenticate"]


def test_wrong_audience_is_rejected(client):
    response = client.post("/v1/reports", json=report_body(), headers=bearer(audience="account"))
    assert response.status_code == 401


def test_wrong_issuer_is_rejected(client):
    response = client.post("/v1/reports", json=report_body(), headers=bearer(issuer=ISSUER + "-evil"))
    assert response.status_code == 401


def test_token_signed_by_another_key_is_rejected(client, other_key):
    response = client.post("/v1/reports", json=report_body(), headers=bearer(signing_key=other_key))
    assert response.status_code == 401


def test_missing_scope_is_403_insufficient_scope(client):
    response = client.post("/v1/reports", json=report_body(), headers=bearer(scope="reports:read"))
    assert response.status_code == 403
    assert 'error="insufficient_scope"' in response.headers["www-authenticate"]


def test_device_token_cannot_list_reports(client):
    assert client.get("/v1/reports", headers=bearer(scope="reports:write")).status_code == 403


def test_audience_list_is_accepted(client):
    headers = bearer(audience=["account", "fieldlink-ingest"])
    assert client.post("/v1/reports", json=report_body(), headers=headers).status_code == 201
