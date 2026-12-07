"""A small stand-in for the GitHub Issues REST API, so the demo runs offline at no cost.

It implements only what the connector uses, with GitHub's shapes and headers:
  POST  /repos/{owner}/{repo}/issues          create (201)
  GET   /repos/{owner}/{repo}/issues/{number} read
  PATCH /repos/{owner}/{repo}/issues/{number} close / reopen, then sends a signed webhook
  GET   /search/issues?q=...                  find an issue by a quoted phrase in its body

Faults for testing the connector: every MOCK_RATE_LIMIT_EVERY-th create answers 429 with
Retry-After, every MOCK_FAIL_EVERY-th create answers 502. A browser page at / lists the
issues and closes or reopens them.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import logging
import os
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("github-mock")


@dataclass
class Config:
    token: str = os.environ.get("MOCK_GITHUB_TOKEN", "mock-github-token")
    webhook_url: str = os.environ.get("WEBHOOK_URL", "")
    webhook_secret: str = os.environ.get("WEBHOOK_SECRET", "")
    public_url: str = os.environ.get("PUBLIC_URL", "http://localhost:18090").rstrip("/")
    rate_limit_every: int = int(os.environ.get("MOCK_RATE_LIMIT_EVERY", "0"))
    fail_every: int = int(os.environ.get("MOCK_FAIL_EVERY", "0"))
    # Issues survive restarts, like real GitHub; issue URLs are never reused.
    state_file: str = os.environ.get("MOCK_STATE_FILE", "")


@dataclass
class Issue:
    owner: str
    repo: str
    number: int
    title: str
    body: str
    labels: list[str]
    state: str = "open"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))

    def to_json(self, public_url: str) -> dict:
        return {
            "id": hash((self.owner, self.repo, self.number)) & 0x7FFFFFFF,
            "number": self.number,
            "title": self.title,
            "body": self.body,
            "state": self.state,
            "labels": [{"name": name} for name in self.labels],
            "html_url": f"{public_url}/{self.owner}/{self.repo}/issues/{self.number}",
            "url": f"{public_url}/repos/{self.owner}/{self.repo}/issues/{self.number}",
            "created_at": self.created_at,
        }


class Store:
    def __init__(self, state_file: str = "") -> None:
        self.issues: dict[tuple[str, str], list[Issue]] = {}
        self.create_calls = 0
        self.deliveries: list[dict] = []
        self.lock = threading.Lock()
        self.state_file = state_file
        if state_file and os.path.exists(state_file):
            with open(state_file, encoding="utf-8") as fh:
                for raw in json.load(fh):
                    issue = Issue(**raw)
                    self.repo(issue.owner, issue.repo).append(issue)
            log.info("loaded %d issue(s) from %s", sum(len(v) for v in self.issues.values()), state_file)

    def save(self) -> None:
        if not self.state_file:
            return
        rows = [issue.__dict__ for issues in self.issues.values() for issue in issues]
        tmp = self.state_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rows, fh)
        os.replace(tmp, self.state_file)

    def repo(self, owner: str, repo: str) -> list[Issue]:
        return self.issues.setdefault((owner, repo), [])

    def find(self, owner: str, repo: str, number: int) -> Issue:
        for issue in self.repo(owner, repo):
            if issue.number == number:
                return issue
        raise HTTPException(404, detail={"message": "Not Found"})


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def create_app(config: Config | None = None) -> FastAPI:
    cfg = config or Config()
    store = Store(cfg.state_file)
    app = FastAPI(title="GitHub Issues API (mock)", version="0.1.0")
    app.state.store = store

    def authorize(authorization: Annotated[str | None, Header()] = None) -> None:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() not in ("bearer", "token") or not hmac.compare_digest(token, cfg.token):
            raise HTTPException(401, detail={"message": "Bad credentials"})

    @app.exception_handler(HTTPException)
    async def github_style_errors(_: Request, exc: HTTPException):
        body = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)

    def send_webhook(action: str, issue: Issue) -> None:
        if not cfg.webhook_url:
            return
        payload = {
            "action": action,
            "issue": issue.to_json(cfg.public_url),
            "repository": {"full_name": f"{issue.owner}/{issue.repo}"},
            "sender": {"login": "mock-user"},
        }
        raw = json.dumps(payload).encode()
        delivery = str(uuid.uuid4())
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "GitHub-Hookshot/mock",
            "X-GitHub-Event": "issues",
            "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": sign(cfg.webhook_secret, raw),
        }
        try:
            status = httpx.post(cfg.webhook_url, content=raw, headers=headers, timeout=5).status_code
        except httpx.HTTPError as exc:
            status = f"error: {exc}"
        log.info("webhook %s issues.%s #%s -> %s", delivery, action, issue.number, status)
        with store.lock:
            store.deliveries.append({"delivery": delivery, "action": action, "issue": issue.number, "status": status})

    @app.post("/repos/{owner}/{repo}/issues", status_code=201, dependencies=[Depends(authorize)])
    async def create_issue(owner: str, repo: str, request: Request):
        body = await request.json()
        if not isinstance(body, dict) or not str(body.get("title", "")).strip():
            raise HTTPException(422, detail={"message": "Validation Failed", "errors": [{"field": "title", "code": "missing_field"}]})
        with store.lock:
            store.create_calls += 1
            call = store.create_calls
            if cfg.rate_limit_every and call % cfg.rate_limit_every == 0:
                log.info("create call %d: simulated secondary rate limit", call)
                return JSONResponse(
                    {"message": "You have exceeded a secondary rate limit. Please wait a few minutes before you try again."},
                    status_code=429,
                    headers={"Retry-After": "2", "X-RateLimit-Remaining": "0"},
                )
            if cfg.fail_every and call % cfg.fail_every == 0:
                log.info("create call %d: simulated 502", call)
                return JSONResponse({"message": "Server Error"}, status_code=502)
            issues = store.repo(owner, repo)
            issue = Issue(owner, repo, len(issues) + 1, str(body["title"])[:256], str(body.get("body") or ""),
                          [str(label) for label in body.get("labels") or []])
            issues.append(issue)
            store.save()
        log.info("created %s/%s#%d", owner, repo, issue.number)
        return issue.to_json(cfg.public_url)

    @app.get("/repos/{owner}/{repo}/issues/{number}", dependencies=[Depends(authorize)])
    async def get_issue(owner: str, repo: str, number: int):
        return store.find(owner, repo, number).to_json(cfg.public_url)

    @app.get("/repos/{owner}/{repo}/issues", dependencies=[Depends(authorize)])
    async def list_issues(owner: str, repo: str, state: str = "open"):
        return [i.to_json(cfg.public_url) for i in store.repo(owner, repo) if state == "all" or i.state == state]

    def change_state(owner: str, repo: str, number: int, state: str, background: BackgroundTasks) -> Issue:
        if state not in ("open", "closed"):
            raise HTTPException(422, detail={"message": "Validation Failed"})
        issue = store.find(owner, repo, number)
        if issue.state != state:
            issue.state = state
            with store.lock:
                store.save()
            background.add_task(send_webhook, "closed" if state == "closed" else "reopened", issue)
        return issue

    @app.patch("/repos/{owner}/{repo}/issues/{number}", dependencies=[Depends(authorize)])
    async def update_issue(owner: str, repo: str, number: int, request: Request, background: BackgroundTasks):
        body = await request.json()
        issue = store.find(owner, repo, number)
        if "state" in body:
            issue = change_state(owner, repo, number, body["state"], background)
        return issue.to_json(cfg.public_url)

    @app.get("/search/issues", dependencies=[Depends(authorize)])
    async def search_issues(q: str):
        repo_match = re.search(r"repo:([\w.-]+)/([\w.-]+)", q)
        phrase_match = re.search(r'"([^"]+)"', q)
        if not repo_match:
            raise HTTPException(422, detail={"message": "Validation Failed: q needs repo:owner/name"})
        issues = store.repo(*repo_match.groups())
        hits = [i for i in issues if phrase_match is None or phrase_match.group(1) in i.body]
        return {"total_count": len(hits), "incomplete_results": False, "items": [i.to_json(cfg.public_url) for i in hits]}

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return {"status": "ok"}

    # ---------------------------------------------------------------- browser pages (demo only, no auth)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index():
        rows = []
        for (owner, repo), issues in sorted(store.issues.items()):
            for i in reversed(issues):
                action = "Reopen" if i.state == "closed" else "Close"
                rows.append(
                    f"<tr><td><a href='/{owner}/{repo}/issues/{i.number}'>{owner}/{repo}#{i.number}</a></td>"
                    f"<td>{html.escape(i.title)}</td><td>{i.state}</td>"
                    f"<td><form method='post' action='/ui/{owner}/{repo}/issues/{i.number}/toggle'>"
                    f"<button>{action}</button></form></td></tr>"
                )
        deliveries = "".join(
            f"<li>{d['action']} #{d['issue']} → {html.escape(str(d['status']))}</li>" for d in reversed(store.deliveries[-10:])
        )
        return f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>GitHub mock</title>
<style>body{{font-family:system-ui;max-width:1000px;margin:24px auto;padding:0 16px}}
td,th{{padding:6px 10px;border-bottom:1px solid #8884;text-align:left}}table{{border-collapse:collapse;width:100%}}</style>
</head><body><h1>GitHub Issues (mock)</h1>
<p>Closing an issue sends a signed <code>issues.closed</code> webhook to the ingest API.
Create calls so far: {store.create_calls}.</p>
<table><tr><th>Issue</th><th>Title</th><th>State</th><th></th></tr>{''.join(rows) or '<tr><td colspan=4>No issues yet</td></tr>'}</table>
<h2>Recent webhook deliveries</h2><ul>{deliveries or '<li>None</li>'}</ul></body></html>"""

    @app.get("/{owner}/{repo}/issues/{number}", response_class=HTMLResponse, include_in_schema=False)
    async def issue_page(owner: str, repo: str, number: int):
        i = store.find(owner, repo, number)
        labels = ", ".join(html.escape(label) for label in i.labels)
        return f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>#{i.number}</title></head>
<body style='font-family:system-ui;max-width:900px;margin:24px auto'><p><a href='/'>All issues</a></p>
<h1>{html.escape(i.title)} <small>#{i.number}</small></h1><p>State: <b>{i.state}</b> · Labels: {labels}</p>
<pre style='white-space:pre-wrap'>{html.escape(i.body)}</pre>
<form method='post' action='/ui/{owner}/{repo}/issues/{i.number}/toggle'><button>{'Reopen' if i.state == 'closed' else 'Close'} issue</button></form>
</body></html>"""

    @app.post("/ui/{owner}/{repo}/issues/{number}/toggle", include_in_schema=False)
    async def toggle(owner: str, repo: str, number: int, background: BackgroundTasks):
        issue = store.find(owner, repo, number)
        change_state(owner, repo, number, "open" if issue.state == "closed" else "closed", background)
        return RedirectResponse(f"/{owner}/{repo}/issues/{number}", status_code=303)

    return app


app = create_app()
