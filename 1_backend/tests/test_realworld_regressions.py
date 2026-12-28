from app.analysis.python_ast import PythonAnalyzer
from app.core.models import JobRequest
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot, _score_tree_path
from app.services.requirements import build_requirements
import pytest


def test_relative_imports_not_counted_as_external_dependencies():
    py = PythonAnalyzer()
    fa = py.analyze_file(
        "httpx/_client.py",
        "from ._models import Request\nfrom . import _auth\nimport ssl\n\ndef send(req):\n    return req\n",
    )
    assert fa.imports == ["ssl"]


def test_production_paths_outrank_tests_and_docs():
    prod = _score_tree_path("httpx/_client.py", ["client"], "httpx")
    test_f = _score_tree_path("tests/client/test_auth.py", ["client"], "httpx")
    docs_f = _score_tree_path("docs/conf.py", ["client"], "httpx")
    assert prod < test_f
    assert prod < docs_f


@pytest.mark.asyncio
async def test_scope_all_candidate_evaluates_scoped_requirements():
    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Check local serializer",
        required=[
            "Process supplied text locally.",
            "Locate regular and async Python function definitions.",
        ],
        preferred=["Prefer the Python standard library."],
        local_only=True,
    )
    requirements = build_requirements(req)
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="owner/pure-stdlib",
        commit="0123456789abcdef",
        scope="all",
        files={
            "src/pure_stdlib/core.py": "import json\n\ndef parse(text: str):\n    return json.loads(text)\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=requirements, snapshots=[snap]
    )
    by_req = {f.requirement_id: f for f in report.candidates[0].findings}
    assert set(by_req.keys()) == {"R1", "R2", "P1"}
    assert by_req["R1"].verdict == "supported"
    assert by_req["R2"].verdict == "unknown"
    assert by_req["P1"].verdict == "supported"


@pytest.mark.asyncio
async def test_trigger_blink_not_misclassified_as_link_and_target_path_wins():
    from app.core.models import BlueprintSlot

    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Inspect the infinite whiteboard canvas engine in TypeScript (canvasEngine.ts).",
        required=["Support local-only processing with no outbound network uploads."],
        project={"stack": ["TypeScript", "Vite", "Electron"], "modules": ["src/productivity/canvas/"]},
        slots=[
            BlueprintSlot(
                id="slot-all",
                scope="all",
                label="Whiteboard canvas engine",
                target_path="src/productivity/canvas/canvasEngine.ts",
            )
        ],
        local_only=True,
    )
    requirements = build_requirements(req)
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="SPSQZ/Classified_vault",
        commit="80bcd4ce6c180000000000000000000000000000",
        scope="all",
        files={
            "src/verification/cameraLiveness.ts": "export function triggerBlink() { return true; }\n",
            "src/productivity/canvas/canvasEngine.ts": "export function renderCanvas() { return true; }\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=requirements, snapshots=[snap]
    )
    cand = report.candidates[0]
    assert cand.scope != "link"
    assert cand.entry is not None
    assert cand.entry.path == "src/productivity/canvas/canvasEngine.ts"
    assert cand.entry.symbol == "renderCanvas"
    assert "Python stdlib" not in report.build_vs_reuse[0].custom_alternative
    assert "decorator-inclusive" not in report.review_cases[0]


@pytest.mark.asyncio
async def test_invalid_explicit_repositories_do_not_trigger_global_search():
    import httpx
    from app.services.github import GitHubClient

    called_search = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called_search
        if request.url.path == "/search/repositories":
            called_search = True
        return httpx.Response(200, json={"items": []})

    analyzer = RepositoryAnalyzer(github=GitHubClient(token="", transport=httpx.MockTransport(handler)))

    async def progress(status: str, stage: str, message: str, scope: str | None = None) -> None:
        pass

    req = JobRequest(
        query="Inspect internal service",
        repositories=["http://127.0.0.1:8000/a/b", "https://evil.example.com/x/y", "not-a-repo"],
        local_only=True,
    )
    report = await analyzer.run(req, progress)
    assert called_search is False
    assert report.candidates == []
    assert any("Rejected invalid or disallowed repository identifier" in lim for lim in report.limitations)
