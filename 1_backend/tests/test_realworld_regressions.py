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
async def test_dependencies_scoped_to_entry_call_path():
    from app.core.models import BlueprintSlot

    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Inspect canvas engine in TypeScript (canvasEngine.ts).",
        required=["Process data locally."],
        project={"stack": ["TypeScript"], "modules": ["src/canvas/"]},
        slots=[BlueprintSlot(id="s1", scope="all", target_path="src/canvas/canvasEngine.ts")],
        local_only=True,
    )
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="org/mixed-ts",
        commit="cccccccccccccccccccccccccccccccccccccccc",
        scope="all",
        files={
            "package.json": '{"name":"mixed-ts","dependencies":{"qrcode":"^1.5.4","@vladmandic/face-api":"^1.7.15"}}',
            "src/canvas/canvasEngine.ts": "export function drawStroke(x: number) { return x * 2; }\n",
            "src/other/unrelated.ts": "import QRCode from 'qrcode';\nexport function makeQr() { return QRCode; }\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=build_requirements(req), snapshots=[snap]
    )
    dep_summary = report.dependency_risks[0]
    assert dep_summary.required_dependencies == []
    assert any("outside the selected entry call path" in note for note in dep_summary.maintenance_notes)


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


@pytest.mark.asyncio
async def test_pyproject_outranks_dev_requirements_and_populates_manifest_and_http_rules():
    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Find reusable Python HTTP request handling for a FastAPI service.",
        required=[
            "Support asynchronous HTTP requests.",
            "Allow a request timeout to be configured.",
        ],
        preferred=["Prefer fewer required dependencies."],
        local_only=True,
    )
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="encode/httpx",
        commit="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        scope="all",
        files={
            "pyproject.toml": '[project]\nname = "httpx"\nlicense = "BSD-3-Clause"\ndependencies = ["httpcore==1.*", "typing-extensions>=4.0"]\n',
            "requirements.txt": "trio==0.31.0\nmkdocs==1.6.1\npytest==8.4.1\n",
            "docs/requirements.txt": "sphinx==7.2.6\n",
            "httpx/_transports/asgi.py": "import trio\nasync def handle_async_request(req):\n    return req\n",
            "httpx/_client.py": "import httpcore\nimport typing_extensions\nasync def request(method, url, timeout=5.0):\n    return await httpcore.send(method, url, timeout=timeout)\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=build_requirements(req), snapshots=[snap]
    )
    cand = report.candidates[0]
    assert cand.entry is not None
    assert cand.entry.path == "httpx/_client.py"
    assert cand.scope == "all"

    deps = {d.name.lower(): d for d in cand.dependencies}
    assert deps["httpcore"].kind == "required"
    assert deps["httpcore"].manifest == "pyproject.toml"
    assert deps["typing_extensions"].kind == "required"
    assert deps["typing_extensions"].manifest == "pyproject.toml"
    assert "trio" not in {d.name.lower() for d in cand.dependencies if d.kind == "required"}
    assert "mkdocs" not in {d.name.lower() for d in cand.dependencies if d.kind == "required"}
    dep_risk = report.dependency_risks[0]
    assert any(p.startswith("trio ") for p in dep_risk.optional_dependencies)
    assert not any("sphinx" in p for p in dep_risk.required_dependencies)

    by_req = {f.requirement_id: f for f in cand.findings}
    assert by_req["R1"].verdict == "supported"
    assert "Parser implementation" not in by_req["R1"].reason
    assert by_req["R2"].verdict == "supported"
    assert by_req["P1"].verdict == "supported"
    assert by_req["R3"].verdict == "unknown"
    assert "declared external dependency" in by_req["R3"].reason


@pytest.mark.asyncio
async def test_prepare_url_not_misclassified_as_link_scope():
    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Inspect Python HTTP client requests library.",
        required=["Allow a request timeout to be configured."],
        local_only=True,
    )
    snap = RepositorySnapshot(
        candidate_id="C2",
        repository="psf/requests",
        commit="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        scope="all",
        files={
            "src/requests/models.py": (
                'from urllib.parse import quote\n'
                'def prepare_url(url):\n'
                '    """See https://github.com/psf/requests/issues/1"""\n'
                '    return quote(url)\n'
            ),
            "src/requests/sessions.py": "def request(method, url, timeout=None):\n    return (method, url, timeout)\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=build_requirements(req), snapshots=[snap]
    )
    cand = report.candidates[0]
    assert cand.scope == "all"
    assert cand.entry is not None
    assert cand.entry.path == "src/requests/sessions.py"


def test_input_parser_handles_mermaid_only_package_json_and_design_doc():
    from app.core.models import ParseInputRequest
    from app.services.input_parser import parse_user_input

    mmd = parse_user_input(
        ParseInputRequest(content="flowchart TD\n  A[Browser] --> B[API]\n", filename="flow.mmd")
    )
    assert mmd.detected_format == "mermaid"
    assert "flowchart TD" not in mmd.query

    pkg = parse_user_input(
        ParseInputRequest(
            content='{"name": "pulsefetch-web", "dependencies": {"axios": "^1.6.0", "react": "^18.2.0"}}',
            filename="package.json",
        )
    )
    assert "axios" in pkg.query and "react" in pkg.query

    design = parse_user_input(
        ParseInputRequest(
            content="Yes, exactly. Building a human profile model.\n\n# 1. Mental\n\n| Sub | Param |\n|---|---|\n| Mood | Stress |\n\n```json\n{\"id\": 1}\n```\n",
            filename="parameter.md",
        )
    )
    assert not design.query.lower().startswith("1. mental")
    assert "Yes, exactly" not in design.query
    assert "| Sub |" not in design.query
    assert '"id": 1' not in design.query
    assert any("design/reference Markdown doc" in w for w in design.warnings)
