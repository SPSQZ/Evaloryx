from __future__ import annotations

from urllib.parse import quote

from app.core.security import (
    SecurityValidationError,
    is_valid_commit_sha,
    normalize_github_repo,
    validate_repo_path,
)


def inclusive_to_half_open(first: int, last: int) -> tuple[int, int]:
    """Convert 1-based inclusive [first, last] to 0-based half-open [start, stop).

    Subtracts 1 from start only, preserving inclusive end line numbering in GitHub anchors.
    """
    if first < 1 or last < first:
        raise ValueError(f"Invalid 1-based inclusive range [{first}, {last}]")
    return first - 1, last


def permalink_half_open(repo: str, sha: str, path: str, start: int, stop: int) -> str:
    """Zero-based, half-open range [start, stop) permalink formatter (Candidate D boundary)."""
    if start < 0 or stop <= start:
        raise ValueError(f"Invalid zero-based half-open range [{start}, {stop})")
    return f"https://github.com/{repo}/blob/{sha}/{quote(path, safe='/')}#L{start + 1}-L{stop}"


def build_validated_permalink(
    repo: str,
    sha: str,
    path: str,
    first: int,
    last: int,
    total_lines: int | None = None,
) -> str | None:
    """Validate repo, pinned commit SHA, path, and inclusive bounds before building a GitHub permalink.

    Returns None for illustrative/fictional revisions or invalid ranges so unverified links are never emitted.
    """
    normalized = normalize_github_repo(repo)
    if not normalized or not is_valid_commit_sha(sha):
        return None
    try:
        safe_path = validate_repo_path(path)
    except SecurityValidationError:
        return None
    if first < 1 or last < first:
        return None
    if total_lines is not None and last > total_lines:
        return None
    start, stop = inclusive_to_half_open(first, last)
    return permalink_half_open(normalized, sha, safe_path, start, stop)
