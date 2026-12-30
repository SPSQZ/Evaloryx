from app.core.jobs import JobStore
from app.core.storage import SQLiteStorage
from fastapi.testclient import TestClient
from app.main import app


def test_sqlite_fts5_indexes_searches_and_deduplicates():
    store = SQLiteStorage(":memory:")
    sha = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    code = (
        "import ast\n\n"
        "def extract_decorators(source_text):\n"
        "    return [n.lineno for n in ast.walk(ast.parse(source_text))]\n"
    )
    store.index_file("org/demo-repo", sha, "analysis/spans.py", ["extract_decorators"], code)
    # Re-indexing same (repo, sha, path) must replace, not duplicate
    store.index_file("org/demo-repo", sha, "analysis/spans.py", ["extract_decorators"], code)

    hits, total, engine = store.search_files("extract_decorators")
    assert total == 1
    assert len(hits) == 1
    assert engine == "sqlite_fts5"
    assert hits[0]["path"] == "analysis/spans.py"
    assert hits[0]["line_number"] == 3

    # Exact word inside body (not symbol name)
    body_hits, _, _ = store.search_files("lineno")
    assert len(body_hits) == 1
    assert body_hits[0]["line_number"] == 4

    # Repo filter excludes non-matching repos
    none_hits, _, _ = store.search_files("lineno", repo="other/repo")
    assert none_hits == []


def test_index_search_endpoint_returns_validated_permalink(tmp_path, monkeypatch):
    storage = SQLiteStorage(str(tmp_path / "fts.db"))
    sha = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    storage.index_file(
        "encode/httpx",
        sha,
        "httpx/_client.py",
        ["AsyncClient"],
        "class AsyncClient:\n    async def send(self, req):\n        return req\n",
    )
    monkeypatch.setattr("app.api.routes.store", JobStore(storage=storage))

    client = TestClient(app)
    res = client.get("/index/search", params={"q": "AsyncClient"})
    assert res.status_code == 200
    body = res.json()
    assert body["indexed_files_total"] == 1
    assert len(body["hits"]) == 1
    assert body["hits"][0]["permalink"] == f"https://github.com/encode/httpx/blob/{sha}/httpx/_client.py#L1-L1"
