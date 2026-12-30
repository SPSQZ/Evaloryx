import json

import httpx
import pytest

from app.analysis.manifest import parse_manifest
from app.analysis.universal_slicer import detect_language_from_path, slice_relevant_windows
from app.core.models import JobRequest
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot
from app.services.github import GitHubClient
from app.services.llm import ConfigurableLLMClient
from app.services.requirements import build_requirements
from app.services.scout import run_fast_scout


class FakeLLMTransport:
    def __init__(self, router):
        self.router = router
        self.calls = 0

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self.router(system_prompt, user_prompt)


def test_universal_slicer_handles_cs_rs_dart_and_sh():
    cs_src = "\n".join(
        [
            "using System;",
            "namespace ScreenPano {",
            "  public class ScrollCaptureEngine {",
            "    public void StitchFrame(byte[] frame, int offsetY) {",
            "      // blend overlapping pixels",
            "    }",
            "  }",
            "}",
        ]
    )
    assert detect_language_from_path("src/ScrollCapture.cs") == "C#"
    assert detect_language_from_path("src/lib.rs") == "Rust"
    assert detect_language_from_path("lib/main.dart") == "Dart"
    assert detect_language_from_path("scripts/run.sh") == "Shell"

    windows = slice_relevant_windows(cs_src, ["StitchFrame", "overlapping"])
    assert len(windows) >= 1
    assert windows[0].start_line <= 4 <= windows[0].end_line
    assert windows[0].symbol_hint in {"ScrollCaptureEngine", "StitchFrame"}


def test_multi_ecosystem_manifest_parsers():
    go_m = parse_manifest("go.mod", "module x\nrequire (\n  github.com/gin-gonic/gin v1.10.0\n  golang.org/x/net v0.20.0 // indirect\n)\n")
    assert go_m.required_packages["github.com/gin-gonic/gin"] == "v1.10.0"
    assert "golang.org/x/net" in go_m.optional_packages

    cargo_m = parse_manifest("Cargo.toml", '[package]\nname = "demo"\nlicense = "MIT"\n[dependencies]\nserde = "1.0"\n[dev-dependencies]\ntokio-test = "0.4"\n')
    assert cargo_m.license_name == "MIT"
    assert cargo_m.required_packages["serde"] == "1.0"
    assert cargo_m.optional_packages["tokio-test"] == "0.4"

    cs_m = parse_manifest("App/ScreenPano.csproj", '<Project><ItemGroup><PackageReference Include="SharpDX.Direct3D11" Version="4.2.0" /></ItemGroup></Project>')
    assert cs_m.required_packages["sharpdx.direct3d11"] == "4.2.0"

    pom_m = parse_manifest("pom.xml", "<dependency><artifactId>gson</artifactId><version>2.11.0</version></dependency><dependency><artifactId>junit</artifactId><version>5.10</version><scope>test</scope></dependency>")
    assert pom_m.required_packages["gson"] == "2.11.0"
    assert pom_m.optional_packages["junit"] == "5.10"

    gem_m = parse_manifest("Gemfile", "gem 'rails', '~> 7.1'\n")
    assert gem_m.required_packages["rails"] == "~> 7.1"

    comp_m = parse_manifest("composer.json", '{"license":"MIT","require":{"php":">=8.2","guzzlehttp/guzzle":"^7.8"}}')
    assert comp_m.required_packages["guzzlehttp/guzzle"] == "^7.8"
    assert "php" not in comp_m.required_packages

    pub_m = parse_manifest("pubspec.yaml", "dependencies:\n  flutter:\n    sdk: flutter\n  http: ^1.2.0\ndev_dependencies:\n  test: ^1.25.0\n")
    assert pub_m.required_packages["http"] == "^1.2.0"
    assert pub_m.optional_packages["test"] == "^1.25.0"


@pytest.mark.asyncio
async def test_universal_csharp_repo_with_ai_fins_and_synthesis():
    def router(sys_p: str, usr_p: str) -> str:
        if "requirement decomposition" in sys_p:
            return json.dumps({"requirements": [], "search_terms": ["StitchFrame", "ScrollCapture"]})
        if "file selector" in sys_p:
            return json.dumps({
                "paths": ["src/ScrollCapture.cs", "FAKE/HALLUCINATED.cs"],
                "code_terms": ["StitchFrame"],
            })
        if "synthesis writer" in sys_p:
            return json.dumps({"synthesis": "C1 implements scrolling stitch capture in C# with SharpDX [C1-S1]."})
        return json.dumps({
            "summary": "C# scrolling screenshot stitcher using SharpDX.",
            "verdicts": [
                {
                    "requirement_id": "R1",
                    "verdict": "supported",
                    "reason": "StitchFrame blends overlapping frames.",
                    "cited_source_ids": ["C1-S1", "FAKE-ID"],
                }
            ],
            "hidden_notes": ["Uses Direct3D11 frame capture."],
            "adaptation_ideas": ["Extract StitchFrame into a reusable class library."],
        })

    llm = ConfigurableLLMClient(transport=FakeLLMTransport(router))
    analyzer = RepositoryAnalyzer(llm=llm)
    req = JobRequest(
        query="Find scrolling screenshot stitching in C#.",
        required=["Stitch overlapping screen frames into one PNG."],
        local_only=False,
    )
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="SPSQZ/1_scroller-shot",
        commit="1111111111111111111111111111111111111111",
        scope="all",
        files={
            "ScreenPano.csproj": '<Project><ItemGroup><PackageReference Include="SharpDX" Version="4.2.0" /></ItemGroup></Project>',
            "src/ScrollCapture.cs": "public class ScrollCapture {\n  public void StitchFrame(byte[] a, byte[] b) {\n    // overlap blend\n  }\n}\n",
        },
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=build_requirements(req), snapshots=[snap]
    )
    cand = report.candidates[0]
    assert cand.language == "C#"
    assert cand.analysis_mode == "text_inspection"
    assert cand.summary == "C# scrolling screenshot stitcher using SharpDX."
    assert cand.adaptation_ideas == ["Extract StitchFrame into a reusable class library."]
    assert report.ai_synthesis == "C1 implements scrolling stitch capture in C# with SharpDX [C1-S1]."
    assert any(s.path == "src/ScrollCapture.cs" for s in report.sources)
    r1 = next(f for f in cand.findings if f.requirement_id == "R1")
    assert r1.verdict == "supported"
    assert r1.sources == ["C1-S1"]

    # Verify hallucinated file path is strictly filtered out by select_key_files
    sel = await llm.select_key_files(
        query="stitch",
        required=[],
        tree_paths=["src/ScrollCapture.cs", "README.md"],
        readme_excerpt="ScreenPano",
        code_terms=["stitch"],
    )
    assert sel is not None
    assert sel.paths == ["src/ScrollCapture.cs"]


@pytest.mark.asyncio
async def test_scout_uses_ai_planner_and_in_readme_fallback():
    def router(sys_p: str, usr_p: str) -> str:
        return json.dumps({
            "queries": [
                {"scope": "all", "kind": "domain_repo", "query": "scrolling screenshot stitch", "rationale": "AI concept query"},
            ],
            "target_extensions": [".cs"],
            "code_terms": ["StitchFrame"],
            "inferred_language": "csharp",
        })

    seen_q: list[str] = []

    def gh_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/repositories":
            seen_q.append(request.url.params.get("q", ""))
            return httpx.Response(200, json={"items": [{"full_name": "org/scroll-stitch", "html_url": "https://github.com/org/scroll-stitch", "stargazers_count": 42, "language": "C#"}]})
        return httpx.Response(200, json={"items": []})

    llm = ConfigurableLLMClient(transport=FakeLLMTransport(router))
    gh = GitHubClient(token="", transport=httpx.MockTransport(gh_handler))
    res = await run_fast_scout(
        JobRequest(query="ScreenPano: stitch overlapping scrolling screenshots", local_only=False),
        github=gh,
        llm=llm,
    )
    assert "scrolling screenshot stitch" in seen_q
    assert any("in:readme" in q.query for q in res.queries_run)
    assert res.leads[0].repository == "org/scroll-stitch"
    await gh.aclose()


def test_loopback_ollama_allowed_under_local_only_and_error_recorded(monkeypatch):
    from app.core import config

    monkeypatch.setattr(config.settings, "llm_provider", "openai")
    monkeypatch.setattr(config.settings, "llm_base_url", "http://127.0.0.1:11434/v1")
    monkeypatch.setattr(config.settings, "openai_api_key", "")
    client = ConfigurableLLMClient()
    st = client.status(local_only=True)
    assert st.available is True
    assert st.provider == "openai-local"
