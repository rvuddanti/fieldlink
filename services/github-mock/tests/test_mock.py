from fastapi.testclient import TestClient

from github_mock.main import Config, create_app

AUTH = {"Authorization": "Bearer t"}


def make_client(**overrides) -> TestClient:
    config = Config(token="t", webhook_url="", webhook_secret="s", public_url="http://gh.test", **overrides)
    return TestClient(create_app(config))


def test_requires_token():
    client = make_client()
    response = client.post("/repos/acme/r/issues", json={"title": "x"})
    assert response.status_code == 401
    assert response.json() == {"message": "Bad credentials"}


def test_create_get_search_and_close():
    client = make_client()
    created = client.post("/repos/acme/r/issues", json={"title": "Crash", "body": "id fieldlink-report:abc", "labels": ["fieldlink"]}, headers=AUTH)
    assert created.status_code == 201
    issue = created.json()
    assert issue["number"] == 1
    assert issue["html_url"] == "http://gh.test/acme/r/issues/1"

    found = client.get("/search/issues", params={"q": 'repo:acme/r "fieldlink-report:abc" in:body'}, headers=AUTH).json()
    assert [i["number"] for i in found["items"]] == [1]
    missing = client.get("/search/issues", params={"q": 'repo:acme/r "fieldlink-report:zzz"'}, headers=AUTH).json()
    assert missing["total_count"] == 0

    closed = client.patch("/repos/acme/r/issues/1", json={"state": "closed"}, headers=AUTH)
    assert closed.json()["state"] == "closed"


def test_simulated_rate_limit_every_nth_create():
    client = make_client(rate_limit_every=2)
    first = client.post("/repos/acme/r/issues", json={"title": "a"}, headers=AUTH)
    second = client.post("/repos/acme/r/issues", json={"title": "b"}, headers=AUTH)
    assert first.status_code == 201
    assert second.status_code == 429
    assert second.headers["retry-after"] == "2"


def test_issues_survive_a_restart(tmp_path):
    state = str(tmp_path / "issues.json")
    first = make_client(state_file=state)
    first.post("/repos/acme/r/issues", json={"title": "a"}, headers=AUTH)
    first.patch("/repos/acme/r/issues/1", json={"state": "closed"}, headers=AUTH)

    restarted = make_client(state_file=state)
    assert restarted.get("/repos/acme/r/issues/1", headers=AUTH).json()["state"] == "closed"
    created = restarted.post("/repos/acme/r/issues", json={"title": "b"}, headers=AUTH).json()
    assert created["number"] == 2  # numbers are never reused


def test_missing_title_is_422():
    client = make_client()
    assert client.post("/repos/acme/r/issues", json={"body": "no title"}, headers=AUTH).status_code == 422
