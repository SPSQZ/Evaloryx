import httpx
import pytest

from app.core.config import settings
from app.core.models import JobRequest
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot
from app.services.github import GitHubRateLimitError
from app.services.llm import ConfigurableLLMClient
from app.services.requirements import build_requirements_and_queries


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_gemini_decomposition_and_grounded_evaluation():
    """Verify real Gemini API requirement decomposition and source-grounded candidate reasoning."""
    if not settings.gemini_api_key and not settings.openai_api_key and not settings.llm_api_key:
        pytest.skip("No live LLM API key configured in .env")

    llm = ConfigurableLLMClient()
    req = JobRequest(
        query="Find reusable Python async HTTP client or serializer functions and verify local processing",
        required=["Process supplied input locally without hidden telemetry uploads."],
        preferred=["Prefer permissive licenses and minimal dependencies."],
        local_only=False,
    )
    reqs, queries = await build_requirements_and_queries(req, llm)
    assert len(reqs) >= 1
    assert len(queries) >= 3

    # Fetch two real pinned Python files directly from raw.githubusercontent.com (zero REST quota used)
    itsd_sha = "672971d66a2ef9f85151e53283113f33d642dabd"
    httpx_sha = "e347fb5e93b91f7cf63a575f595f33db8d90fe20"
    async with httpx.AsyncClient(timeout=15) as client:
        itsd_json = (await client.get(f"https://raw.githubusercontent.com/pallets/itsdangerous/{itsd_sha}/src/itsdangerous/_json.py")).text
        itsd_readme = (await client.get(f"https://raw.githubusercontent.com/pallets/itsdangerous/{itsd_sha}/README.md")).text
        httpx_auth = (await client.get(f"https://raw.githubusercontent.com/encode/httpx/{httpx_sha}/httpx/_auth.py")).text
        httpx_readme = (await client.get(f"https://raw.githubusercontent.com/encode/httpx/{httpx_sha}/README.md")).text

    analyzer = RepositoryAnalyzer(llm=llm)
    snaps = [
        RepositorySnapshot(
            candidate_id="C1",
            repository="pallets/itsdangerous",
            commit=itsd_sha,
            files={"README.md": itsd_readme, "src/itsdangerous/_json.py": itsd_json},
        ),
        RepositorySnapshot(
            candidate_id="C2",
            repository="encode/httpx",
            commit=httpx_sha,
            files={"README.md": httpx_readme, "httpx/_auth.py": httpx_auth},
        ),
    ]
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=reqs, snapshots=snaps, search_queries=queries
    )
    assert report.metrics is not None
    assert report.metrics.llm_calls >= 2
    assert report.metrics.ai_provider == "gemini"
    assert len(report.candidates) == 2
    assert all(s.permalink and s.permalink.startswith("https://github.com/") for s in report.sources)


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_github_and_gemini_end_to_end():
    """Live integration test hitting api.github.com and configured Gemini provider."""
    if not settings.gemini_api_key and not settings.openai_api_key and not settings.llm_api_key:
        pytest.skip("No live LLM API key configured in .env")

    rl = httpx.get("https://api.github.com/rate_limit", timeout=10).json()["resources"]["core"]
    if rl["remaining"] < 8 and not settings.github_token:
        pytest.skip(f"Unauthenticated GitHub API quota too low ({rl['remaining']}/60); set GITHUB_TOKEN in .env")

    analyzer = RepositoryAnalyzer()

    async def progress(status: str, stage: str, message: str, scope: str | None = None) -> None:
        pass

    req = JobRequest(
        query="Find Python implementation that supports async functions or async HTTP requests",
        required=["Process supplied inputs locally without unexpected remote telemetry."],
        preferred=["Prefer permissive licenses and clear dependencies."],
        repositories=["https://github.com/pallets/itsdangerous", "https://github.com/encode/httpx"],
        local_only=False,
    )
    old_limit = settings.max_files_per_repository
    settings.max_files_per_repository = 8
    try:
        report = await analyzer.run(req, progress)
    except GitHubRateLimitError:
        pytest.skip("GitHub API rate limit exhausted")
    finally:
        settings.max_files_per_repository = old_limit

    assert report.illustrative is False
    assert len(report.candidates) == 2
    assert any(s.permalink and s.permalink.startswith("https://github.com/") for s in report.sources)
