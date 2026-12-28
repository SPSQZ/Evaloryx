import base64
import json
import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.jobs import JobStore, store
from app.core.storage import SQLiteStorage
from app.main import app
from app.services.github import GitHubClient


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def test_health_ready_demo_and_illustrative_endpoints():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    ex = client.get("/examples/source-citations")
    assert ex.status_code == 200
    assert ex.json()["illustrative"] is True

    demo = client.post("/demo/citation-case-study")
    assert demo.status_code == 200
    body = demo.json()
    assert body["illustrative"] is True
    assert len(body["candidates"]) == 5


@pytest.mark.asyncio
async def test_full_job_lifecycle_mocked_github_and_sse_reconnect(tmp_path, monkeypatch):
    # Use isolated SQLite database for this test
    test_storage = SQLiteStorage(str(tmp_path / "e2e.db"))
    test_store = JobStore(storage=test_storage)
    monkeypatch.setattr("app.api.routes.store", test_store)
    monkeypatch.setattr("app.core.jobs.store", test_store)

    sha = "0123456789abcdef0123456789abcdef01234567"
    files = {
        "README.md": "Python import map tools.\n",
        "analysis/spans.py": (
            "import ast\n\n"
            "def spans(text):\n"
            "    for node in ast.walk(ast.parse(text)):\n"
            "        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):\n"
            "            first = min([node.lineno] + [d.lineno for d in node.decorator_list])\n"
            "            yield node.name, first, node.end_lineno\n"
        ),
    }

    def gh_handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p == "/repos/acme/import-map":
            return httpx.Response(200, json={"default_branch": "main", "full_name": "acme/import-map"})
        if p == "/repos/acme/import-map/branches/main":
            return httpx.Response(200, json={"commit": {"sha": sha}})
        if p == f"/repos/acme/import-map/git/trees/{sha}":
            return httpx.Response(
                200,
                json={
                    "truncated": False,
                    "tree": [{"path": path, "type": "blob"} for path in files],
                },
            )
        if p.startswith("/repos/acme/import-map/contents/"):
            rel = p.split("/contents/", 1)[1]
            if rel in files:
                content = files[rel]
                return httpx.Response(200, json={"encoding": "base64", "content": _b64(content), "size": len(content)})
            return httpx.Response(404, json={"message": "Not Found"})
        if p == "/search/code":
            return httpx.Response(401, json={"message": "Requires auth"})
        return httpx.Response(404, json={"message": "Unknown"})

    monkeypatch.setattr(
        "app.api.routes.RepositoryAnalyzer",
        lambda storage=None: __import__("app.services.analyzer", fromlist=["RepositoryAnalyzer"]).RepositoryAnalyzer(
            github=GitHubClient(token="", transport=httpx.MockTransport(gh_handler)),
            storage=test_storage,
        ),
    )

    client = TestClient(app)
    resp = client.post(
        "/jobs",
        json={
            "query": "Find regular and async Python function definitions with decorators",
            "required": [
                "Locate regular and async Python function definitions with start and end lines.",
                "Process supplied source text locally without uploading it.",
            ],
            "preferred": ["Include decorators in the highlighted range."],
            "repositories": ["https://github.com/acme/import-map"],
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    status_resp = client.get(f"/jobs/{job_id}")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "complete"

    report_resp = client.get(f"/jobs/{job_id}/report")
    assert report_resp.status_code == 200
    report = report_resp.json()
    assert report["illustrative"] is False
    assert len(report["candidates"]) == 1
    assert report["candidates"][0]["commit"] == sha
    code_src = next(s for s in report["sources"] if s["kind"] == "code")
    assert code_src["permalink"] == f"https://github.com/acme/import-map/blob/{sha}/analysis/spans.py#L3-L7"

    # Verify SSE stream & Last-Event-ID reconnect replay
    sse_full = client.get(f"/jobs/{job_id}/events")
    assert sse_full.status_code == 200
    events_lines = [line for line in sse_full.text.splitlines() if line.startswith("data: ")]
    assert len(events_lines) >= 3

    sse_reconnect = client.get(f"/jobs/{job_id}/events", headers={"Last-Event-ID": "2"})
    assert sse_reconnect.status_code == 200
    replay_lines = [line for line in sse_reconnect.text.splitlines() if line.startswith("data: ")]
    assert len(replay_lines) == len(events_lines) - 2


def test_job_report_409_and_500_status_codes(tmp_path, monkeypatch):
    test_storage = SQLiteStorage(str(tmp_path / "status.db"))
    test_store = JobStore(storage=test_storage)
    monkeypatch.setattr("app.api.routes.store", test_store)

    from app.core.models import JobRequest

    running = test_store.create(JobRequest(query="Inspect running job"))
    running.status = "active"
    test_store.save_state(running)

    failed = test_store.create(JobRequest(query="Inspect failed job"))
    failed.status = "failed"
    failed.error = "Simulated error"
    test_store.save_state(failed)

    client = TestClient(app)
    assert client.get(f"/jobs/{running.id}/report").status_code == 409
    assert client.get(f"/jobs/{failed.id}/report").status_code == 500
    assert client.get("/jobs/does-not-exist").status_code == 404


def test_idempotency_key_and_restart_persistence_and_active_limit(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.core.models import JobRequest

    db_path = str(tmp_path / "restart.db")
    store_before = JobStore(storage=SQLiteStorage(db_path))
    monkeypatch.setattr("app.api.routes.store", store_before)

    client = TestClient(app)
    r1 = client.post("/jobs", json={"query": "Inspect local parser", "idempotency_key": "same-req-1"})
    r2 = client.post("/jobs", json={"query": "Inspect local parser", "idempotency_key": "same-req-1"})
    assert r1.status_code == 202 and r2.status_code == 202
    assert r1.json()["job_id"] == r2.json()["job_id"]

    # Simulate process restart with fresh JobStore backed by same SQLite file
    store_after = JobStore(storage=SQLiteStorage(db_path))
    restored = store_after.get(r1.json()["job_id"])
    assert restored is not None
    assert restored.id == r1.json()["job_id"]

    # Verify 429 backpressure when active jobs reach limit
    old_max = settings.max_active_jobs
    settings.max_active_jobs = 1
    try:
        j = store_after.create(JobRequest(query="Busy job"))
        j.status = "active"
        monkeypatch.setattr("app.api.routes.store", store_after)
        blocked = client.post("/jobs", json={"query": "Another job"})
        assert blocked.status_code == 429
    finally:
        settings.max_active_jobs = old_max
