import httpx
import pytest

from app.core.security import (
    SecurityValidationError,
    normalize_github_repo,
    redact_secrets,
    validate_outbound_github_url,
    validate_repo_path,
)
from app.services.github import GitHubClient, GitHubNotFoundError, GitHubRateLimitError


def test_normalize_github_repo_and_ssrf_blocking():
    assert normalize_github_repo("https://github.com/fastapi/fastapi.git") == "fastapi/fastapi"
    assert normalize_github_repo("owner/repo") == "owner/repo"
    assert normalize_github_repo("not-a-repo") is None
    assert normalize_github_repo("https://evil.example.com/owner/repo") is None
    assert normalize_github_repo("http://127.0.0.1/owner/repo") is None

    with pytest.raises(SecurityValidationError):
        validate_outbound_github_url("http://127.0.0.1:8000/repos/a/b")
    with pytest.raises(SecurityValidationError):
        validate_outbound_github_url("https://169.254.169.254/latest/meta-data")
    with pytest.raises(SecurityValidationError):
        validate_outbound_github_url("https://evil.com/api")


def test_path_traversal_and_secret_redaction():
    assert validate_repo_path("src/app/main.py") == "src/app/main.py"
    with pytest.raises(SecurityValidationError):
        validate_repo_path("../../etc/passwd")
    with pytest.raises(SecurityValidationError):
        validate_repo_path("src\\windows\\path.py")

    redacted = redact_secrets("failed with token ghp_1234567890abcdef and Bearer secret.tok")
    assert "ghp_" not in redacted
    assert "secret.tok" not in redacted


@pytest.mark.asyncio
async def test_github_client_rate_limit_binary_and_not_found():
    import base64

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.host == "raw.githubusercontent.com":
            if request.url.path.endswith("/raw_ok.py"):
                return httpx.Response(200, content=b"def ok():\n    return 1\n")
            return httpx.Response(404)
        if request.url.path == "/repos/owner/rate-limited":
            return httpx.Response(429, headers={"X-RateLimit-Remaining": "0", "Retry-After": "0"})
        if request.url.path == "/repos/owner/missing":
            return httpx.Response(404, json={"message": "Not Found"})
        if request.url.path.endswith("/contents/bin.dat"):
            encoded = base64.b64encode(b"\x00\x01\x02binary").decode("ascii")
            return httpx.Response(200, json={"encoding": "base64", "content": encoded, "size": 9})
        return httpx.Response(200, json={"default_branch": "main"})

    client = GitHubClient(token="", transport=httpx.MockTransport(handler))
    with pytest.raises(GitHubRateLimitError):
        await client.repository("owner/rate-limited")
    assert calls == 3

    with pytest.raises(GitHubNotFoundError):
        await client.repository("owner/missing")

    raw_fetched = await client.fetch_file("owner/repo", "raw_ok.py", "0123456789abcdef")
    assert raw_fetched.is_binary is False
    assert "def ok()" in raw_fetched.content

    fetched = await client.fetch_file("owner/repo", "bin.dat", "0123456789abcdef")
    assert fetched.is_binary is True
