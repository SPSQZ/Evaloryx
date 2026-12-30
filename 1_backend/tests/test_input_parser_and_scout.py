import pytest
from fastapi.testclient import TestClient

from app.core.models import BlueprintSlot, JobRequest, ParseInputRequest, ProjectContext
from app.core.storage import SQLiteStorage
from app.main import app
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot
from app.services.input_parser import parse_user_input
from app.services.requirements import build_requirements
from app.services.scout import build_scout_queries, run_fast_scout


def test_parse_markdown_with_mermaid_preserves_structure():
    md = """# Code Search App

Build a FastAPI and React code search assistant using `1_backend/` and `2_frontend/`.

## Required
- Support async Python function extraction.
- Keep supplied source local without network uploads.

## Preferred
- Prefer Python standard library.

```mermaid
flowchart LR
  P[AST Parser] -->|line spans| L[GitHub Permalink Builder]
  L --> V[React Citation View]
```
"""
    parsed = parse_user_input(ParseInputRequest(content=md, filename="spec.md"))
    assert parsed.detected_format == "markdown"
    assert "FastAPI" in parsed.stack
    assert "React" in parsed.stack
    assert "Python" in parsed.stack
    assert "1_backend/" in parsed.modules
    assert len(parsed.slots) == 3
    assert len(parsed.edges) == 2
    assert parsed.slots[0].scope == "extract"
    assert parsed.slots[1].scope == "link"
    assert parsed.slots[2].scope == "view"
    assert "receives from AST Parser" in (parsed.slots[1].required_behavior or "")
    assert len(parsed.required) == 2
    assert len(parsed.preferred) == 1


def test_parse_graph_json_and_bare_repo_url():
    graph = """{
      "nodes": [
        {"id": "1", "data": {"label": "Whiteboard Canvas", "path": "src/canvas.ts"}},
        {"id": "2", "data": {"label": "History Undo Stack", "path": "src/history.ts"}}
      ],
      "edges": [{"source": "1", "target": "2", "label": "actions"}]
    }"""
    parsed = parse_user_input(ParseInputRequest(content=graph, filename="arch.json"))
    assert parsed.detected_format == "json"
    assert len(parsed.slots) == 2
    assert parsed.slots[0].target_path == "src/canvas.ts"
    assert "Whiteboard Canvas -> History Undo Stack" in parsed.data_flow

    url_parsed = parse_user_input(ParseInputRequest(content="https://github.com/encode/httpx"))
    assert url_parsed.detected_format == "repo_url"
    assert url_parsed.repositories == ["encode/httpx"]
    assert len(url_parsed.clarifying_questions) == 1


def test_parse_vague_diagram_asks_clarifying_questions():
    vague = """```mermaid
flowchart LR
  A[Service] --> B[Processor] --> C[Store]
```"""
    parsed = parse_user_input(ParseInputRequest(content=vague))
    assert parsed.detected_format == "mermaid"
    assert len(parsed.clarifying_questions) >= 2


def test_build_scout_queries_keeps_roles_and_language_scoped():
    req = JobRequest(
        query="Add clickable GitHub source citations with async Python parsing and decorators",
        required=["Locate regular and async Python function definitions."],
        project=ProjectContext(stack=["Python", "FastAPI"]),
        slots=[
            BlueprintSlot(id="s1", scope="extract", label="AST Span Extractor", required_behavior="Parse async Python functions"),
            BlueprintSlot(id="s2", scope="link", label="GitHub Permalink Builder", required_behavior="Encode path and commit line anchors"),
        ],
    )
    qs = build_scout_queries(req, build_requirements(req), max_queries=4)
    scopes = {q.scope for q in qs}
    assert "extract" in scopes
    assert "link" in scopes
    assert all("language:python" in q.query for q in qs)
    assert any(q.kind == "code_signature" for q in qs)
    assert all("loads" not in q.query and "dumps" not in q.query for q in qs)


class FakeGitHub:
    def __init__(self, search_map=None, repos=None):
        self.token = ""
        self.request_count = 0
        self.search_map = search_map or {}
        self.repos = repos or {}
        self.queries_seen = []

    def normalize_repo(self, value: str):
        v = value.strip().removeprefix("https://github.com/").strip("/")
        return v if "/" in v else None

    async def search_repositories(self, query: str, limit: int = 5):
        self.request_count += 1
        self.queries_seen.append(query)
        for key, items in self.search_map.items():
            if key in query.lower():
                return items[:limit]
        return []

    async def repository(self, full_name: str):
        self.request_count += 1
        return {"default_branch": "main", "private": False}

    async def resolve_commit(self, full_name: str, branch: str):
        self.request_count += 1
        return self.repos[full_name]["sha"]

    async def tree(self, full_name: str, sha: str):
        self.request_count += 1
        return {
            "truncated": False,
            "tree": [{"type": "blob", "path": p} for p in self.repos[full_name]["files"]],
        }

    async def fetch_file(self, full_name: str, path: str, ref: str, prefer_raw: bool = True):
        self.request_count += 1
        from app.services.github import FetchedFile

        txt = self.repos[full_name]["files"][path]
        return FetchedFile(path=path, content=txt, size_bytes=len(txt))

    async def aclose(self):
        pass


@pytest.mark.asyncio
async def test_fast_scout_returns_unverified_leads_and_uses_fallback():
    gh = FakeGitHub(
        search_map={
            "whiteboard undo": [
                {
                    "full_name": "org/whiteboard-ts",
                    "html_url": "https://github.com/org/whiteboard-ts",
                    "description": "Infinite canvas with undo/redo",
                    "language": "TypeScript",
                    "stargazers_count": 420,
                    "license": {"spdx_id": "MIT"},
                }
            ]
        }
    )
    req = JobRequest(
        query="Infinite whiteboard undo redo stack",
        project=ProjectContext(stack=["TypeScript", "React"]),
        local_only=True,
    )
    res = await run_fast_scout(req, github=gh, limit=5)
    assert len(res.leads) == 1
    assert res.leads[0].repository == "org/whiteboard-ts"
    assert res.leads[0].verified is False
    assert res.leads[0].license == "MIT"
    assert "language:typescript" in res.queries_run[0].query


@pytest.mark.asyncio
async def test_real_adaptive_search_adds_complementary_repo():
    sha1 = "1111111111111111111111111111111111111111"
    sha2 = "2222222222222222222222222222222222222222"
    gh = FakeGitHub(
        search_map={
            "permalink": [
                {"full_name": "org/link-helper"},
            ],
            "github": [
                {"full_name": "org/link-helper"},
            ],
        },
        repos={
            "org/extractor-only": {
                "sha": sha1,
                "files": {
                    "spans.py": (
                        "import ast\n"
                        "def spans(text):\n"
                        "    for n in ast.walk(ast.parse(text)):\n"
                        "        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):\n"
                        "            first = min([n.lineno] + [d.lineno for d in n.decorator_list])\n"
                        "            yield n.name, first, n.end_lineno\n"
                    )
                },
            },
            "org/link-helper": {
                "sha": sha2,
                "files": {
                    "links.py": (
                        "from urllib.parse import quote\n"
                        "def permalink(repo, sha, path, start, stop):\n"
                        "    return f'https://github.com/{repo}/blob/{sha}/{quote(path)}#L{start + 1}-L{stop}'\n"
                    )
                },
            },
        },
    )
    req = JobRequest(
        query="Find async Python function extractor and pinned GitHub permalink builder",
        required=[
            "Locate regular and async Python function definitions with start and end lines.",
            "Link to selected lines at the exact GitHub commit, including spaces.",
        ],
        repositories=["org/extractor-only"],
        max_repositories=2,
        local_only=True,
    )
    events = []

    async def progress(status, stage, message, scope=None):
        events.append((stage, message, scope))

    report = await RepositoryAnalyzer(github=gh).run(req, progress)
    repos = {c.repository for c in report.candidates}
    assert "org/extractor-only" in repos
    assert "org/link-helper" in repos
    assert any("Adaptive Search" in msg for _, msg, _ in events)
    assert "Adaptive Search" in report.coverage.stop_reason


@pytest.mark.asyncio
async def test_knowledge_index_cache_hit_reuses_metadata():
    storage = SQLiteStorage(":memory:")
    analyzer = RepositoryAnalyzer(storage=storage)
    req = JobRequest(
        query="Inspect local parser",
        required=["Process supplied source locally."],
        local_only=True,
    )
    reqs = build_requirements(req)
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="org/local-parser",
        commit="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        scope="all",
        files={"parser.py": "import ast\n\ndef parse(text):\n    return ast.parse(text)\n"},
    )
    _, hits1 = await analyzer.analyze_snapshots(request=req, requirements=reqs, snapshots=[snap])
    rep2, hits2 = await analyzer.analyze_snapshots(request=req, requirements=reqs, snapshots=[snap])
    assert hits1 == 0
    assert hits2 == 1
    assert any("Knowledge Index" in c for c in rep2.candidates[0].caveats)


def test_parse_input_endpoint_smoke():
    client = TestClient(app)
    res = client.post("/inputs/parse", json={"content": "API -> Parser -> Citation View"})
    assert res.status_code == 200
    body = res.json()
    assert len(body["slots"]) == 3
    assert body["data_flow"] == "API -> Parser -> Citation View"
