from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.security import (
    SecurityValidationError,
    is_valid_commit_sha,
    normalize_github_repo,
    redact_secrets,
    validate_outbound_github_url,
    validate_repo_path,
)


class GitHubError(RuntimeError):
    """Base error for read-only GitHub API operations."""


class GitHubRateLimitError(GitHubError):
    """Raised when GitHub API rate limits are exhausted after retries."""


class GitHubNotFoundError(GitHubError):
    """Raised when a repository, ref, or path does not exist or is inaccessible."""


class GitHubAuthError(GitHubError):
    """Raised when GitHub authentication or permission fails."""


class GitHubCodeSearchUnavailable(GitHubError):
    """Raised when GitHub Code Search requires auth or is rate-limited."""


@dataclass
class FetchedFile:
    path: str
    content: str
    size_bytes: int
    is_binary: bool = False


class GitHubClient:
    """Read-only, SSRF-guarded GitHub REST API client with bounded concurrency and retries."""

    def __init__(
        self,
        token: str | None = None,
        api_base: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_base = (api_base or settings.github_api_base).rstrip("/")
        validate_outbound_github_url(self.api_base)
        self.token = token if token is not None else settings.github_token
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Evaloryx-ReadOnly-Analyzer/1.0",
        }
        if self.token:
            self.headers["Authorization"] = f"Bearer {self.token}"
        self._transport = transport
        self._semaphore = asyncio.Semaphore(settings.github_concurrency)
        self._api_client: httpx.AsyncClient | None = None
        self._raw_client: httpx.AsyncClient | None = None
        self.request_count = 0
        self.rate_limit_remaining: int | None = None

    def _get_api_client(self) -> httpx.AsyncClient:
        if self._api_client is None or self._api_client.is_closed:
            self._api_client = httpx.AsyncClient(
                timeout=settings.http_timeout_seconds,
                headers=self.headers,
                transport=self._transport,
                follow_redirects=False,
                limits=httpx.Limits(max_keepalive_connections=10, max_connections=16),
            )
        return self._api_client

    def _get_raw_client(self) -> httpx.AsyncClient:
        if self._raw_client is None or self._raw_client.is_closed:
            self._raw_client = httpx.AsyncClient(
                timeout=settings.http_timeout_seconds,
                headers={"User-Agent": self.headers["User-Agent"]},
                transport=self._transport,
                follow_redirects=False,
                limits=httpx.Limits(max_keepalive_connections=10, max_connections=16),
            )
        return self._raw_client

    async def aclose(self) -> None:
        if self._api_client is not None and not self._api_client.is_closed:
            await self._api_client.aclose()
        if self._raw_client is not None and not self._raw_client.is_closed:
            await self._raw_client.aclose()

    @staticmethod
    def normalize_repo(value: str) -> str | None:
        return normalize_github_repo(value)

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.api_base}{path}"
        validate_outbound_github_url(url)

        last_exc: Exception | None = None
        client = self._get_api_client()
        async with self._semaphore:
            for attempt in range(3):
                self.request_count += 1
                try:
                    response = await client.get(url, params=params)
                except httpx.HTTPError as exc:
                    last_exc = exc
                    await asyncio.sleep(0.25 * (attempt + 1))
                    continue

                remaining = response.headers.get("X-RateLimit-Remaining")
                if remaining is not None and remaining.isdigit():
                    self.rate_limit_remaining = int(remaining)

                if response.status_code == 200:
                    return response.json()

                if response.status_code in {403, 429}:
                    is_rate_limit = (
                        response.status_code == 429
                        or self.rate_limit_remaining == 0
                        or "rate limit" in response.text.lower()
                    )
                    if is_rate_limit:
                        retry_after = response.headers.get("Retry-After")
                        wait = min(float(retry_after), 2.0) if retry_after and retry_after.isdigit() else 0.4 * (attempt + 1)
                        if attempt < 2:
                            await asyncio.sleep(wait)
                            continue
                        raise GitHubRateLimitError("GitHub API rate limit exceeded.")
                    if response.status_code == 403 and path == "/search/code":
                        raise GitHubCodeSearchUnavailable("GitHub code search requires higher permissions or token.")
                    raise GitHubAuthError("GitHub access denied (403); check repository permissions or token.")

                if response.status_code == 401:
                    if path == "/search/code":
                        raise GitHubCodeSearchUnavailable("GitHub code search requires authentication.")
                    raise GitHubAuthError("GitHub authentication failed (401).")

                if response.status_code == 404:
                    raise GitHubNotFoundError(f"GitHub resource not found: {path}")

                if response.status_code in {500, 502, 503, 504} and attempt < 2:
                    await asyncio.sleep(0.3 * (attempt + 1))
                    continue

                raise GitHubError(f"GitHub API error {response.status_code} for {path}")

        raise GitHubError(redact_secrets(f"GitHub request failed for {path}: {last_exc}"))

    async def search_repositories(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        data = await self._get(
            "/search/repositories",
            {"q": query, "sort": "stars", "order": "desc", "per_page": min(limit, 10)},
        )
        return data.get("items", [])

    async def search_code(
        self, query: str, repo: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        q = f"{query} repo:{repo}" if repo else query
        data = await self._get("/search/code", {"q": q, "per_page": min(limit, 20)})
        return data.get("items", [])

    async def repository(self, full_name: str) -> dict[str, Any]:
        normalized = self.normalize_repo(full_name)
        if not normalized:
            raise SecurityValidationError(f"Invalid GitHub repository identifier: {full_name!r}")
        return await self._get(f"/repos/{normalized}")

    async def resolve_commit(self, full_name: str, branch_name: str) -> str:
        normalized = self.normalize_repo(full_name)
        if not normalized:
            raise SecurityValidationError(f"Invalid GitHub repository identifier: {full_name!r}")
        branch = await self._get(f"/repos/{normalized}/branches/{quote(branch_name, safe='')}")
        sha = branch.get("commit", {}).get("sha", "")
        if not is_valid_commit_sha(sha):
            raise GitHubError(f"Could not resolve a valid commit SHA for {normalized}:{branch_name}")
        return sha

    async def tree(self, full_name: str, sha: str) -> dict[str, Any]:
        normalized = self.normalize_repo(full_name)
        if not normalized:
            raise SecurityValidationError(f"Invalid GitHub repository identifier: {full_name!r}")
        if not is_valid_commit_sha(sha):
            raise SecurityValidationError(f"Invalid commit SHA: {sha!r}")
        return await self._get(f"/repos/{normalized}/git/trees/{sha}", {"recursive": "1"})

    async def file(self, full_name: str, path: str, ref: str) -> str:
        fetched = await self.fetch_file(full_name, path, ref)
        if fetched.is_binary:
            raise GitHubError(f"Binary file skipped: {path}")
        return fetched.content

    async def fetch_file(
        self, full_name: str, path: str, ref: str, prefer_raw: bool = True
    ) -> FetchedFile:
        normalized = self.normalize_repo(full_name)
        if not normalized:
            raise SecurityValidationError(f"Invalid GitHub repository identifier: {full_name!r}")
        safe_path = validate_repo_path(path)

        # For pinned commits on public repos, raw.githubusercontent.com avoids consuming REST API core quota.
        if prefer_raw and is_valid_commit_sha(ref):
            raw_url = f"https://raw.githubusercontent.com/{normalized}/{ref}/{quote(safe_path, safe='/')}"
            validate_outbound_github_url(raw_url)
            raw_client = self._get_raw_client()
            async with self._semaphore:
                try:
                    self.request_count += 1
                    resp = await raw_client.get(raw_url)
                    if resp.status_code == 200:
                        raw = resp.content
                        if len(raw) > settings.max_file_bytes:
                            raise GitHubError(f"File {safe_path} exceeds size limit ({len(raw)} bytes).")
                        if b"\x00" in raw[:4096]:
                            return FetchedFile(path=safe_path, content="", size_bytes=len(raw), is_binary=True)
                        try:
                            text = raw.decode("utf-8")
                        except UnicodeDecodeError:
                            text = raw.decode("utf-8", errors="replace")
                        return FetchedFile(path=safe_path, content=text, size_bytes=len(raw), is_binary=False)
                except GitHubError:
                    raise
                except httpx.HTTPError:
                    pass

        data = await self._get(
            f"/repos/{normalized}/contents/{quote(safe_path, safe='/')}",
            {"ref": ref},
        )
        if isinstance(data, list):
            raise GitHubError(f"Path {safe_path} is a directory, not a file.")
        declared_size = int(data.get("size") or 0)
        if declared_size > settings.max_file_bytes:
            raise GitHubError(f"File {safe_path} exceeds size limit ({declared_size} bytes).")
        if data.get("encoding") == "base64":
            raw = base64.b64decode(data["content"])
            if len(raw) > settings.max_file_bytes:
                raise GitHubError(f"Decoded file {safe_path} exceeds size limit.")
            if b"\x00" in raw[:4096]:
                return FetchedFile(path=safe_path, content="", size_bytes=len(raw), is_binary=True)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("utf-8", errors="replace")
            return FetchedFile(path=safe_path, content=text, size_bytes=len(raw), is_binary=False)
        content = data.get("content") or ""
        return FetchedFile(path=safe_path, content=content, size_bytes=len(content.encode("utf-8")))

    @staticmethod
    def permalink(repo: str, sha: str, path: str, start: int, end: int) -> str:
        normalized = normalize_github_repo(repo)
        if not normalized:
            raise SecurityValidationError(f"Invalid GitHub repository for permalink: {repo!r}")
        if not is_valid_commit_sha(sha):
            raise SecurityValidationError(f"Permalink requires a valid commit SHA, got {sha!r}")
        safe_path = validate_repo_path(path)
        if start < 1 or end < start:
            raise ValueError(f"Invalid inclusive line range [{start}, {end}]")
        return f"https://github.com/{normalized}/blob/{sha}/{quote(safe_path, safe='/')}#L{start}-L{end}"
