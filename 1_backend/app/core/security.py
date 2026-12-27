import ipaddress
import re
from urllib.parse import urlparse

from app.core.config import settings

_REPO_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{10,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{10,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{16,}"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
]


class SecurityValidationError(ValueError):
    """Raised when an input URL, host, or file path fails security validation."""


def is_private_or_reserved_host(host: str) -> bool:
    """Block loopback, private IPv4/IPv6, link-local, and local hostnames to prevent SSRF."""
    lowered = host.strip().lower().rstrip(".")
    if lowered in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or lowered.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(lowered.strip("[]"))
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
    except ValueError:
        return False


def validate_outbound_github_url(url: str, allowed_hosts: set[str] | None = None) -> str:
    """Validate that an outbound HTTP request targets an allowed HTTPS GitHub host."""
    allowed = allowed_hosts if allowed_hosts is not None else settings.allowed_hosts_set
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise SecurityValidationError(f"Blocked non-HTTPS outbound URL scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if not host or is_private_or_reserved_host(host):
        raise SecurityValidationError("Blocked outbound request to private or invalid host.")
    if host not in allowed:
        raise SecurityValidationError(f"Blocked outbound host {host!r}; not in allowlist.")
    return url


def normalize_github_repo(value: str) -> str | None:
    """Normalize a GitHub URL or owner/repo identifier while rejecting non-GitHub hosts."""
    raw = value.strip()
    if not raw:
        return None
    if "://" in raw:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        if parsed.scheme.lower() not in {"https", "http"}:
            return None
        if host not in {"github.com", "www.github.com"}:
            return None
        if is_private_or_reserved_host(host):
            return None
        path = parsed.path.strip("/")
    else:
        path = raw.strip("/")

    path = path.removesuffix(".git")
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1]
    if owner in {"..", "."} or repo in {"..", "."}:
        return None
    if not _REPO_SEGMENT_RE.match(owner) or not _REPO_SEGMENT_RE.match(repo):
        return None
    return f"{owner}/{repo}"


def validate_repo_path(path: str) -> str:
    """Ensure a repository file path contains no traversal or control sequences."""
    if not path or "\x00" in path or "\\" in path:
        raise SecurityValidationError("Invalid repository path characters.")
    cleaned = path.lstrip("/")
    parts = cleaned.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise SecurityValidationError(f"Blocked unsafe repository path: {path!r}")
    return cleaned


def is_valid_commit_sha(sha: str) -> bool:
    return bool(_COMMIT_SHA_RE.match(sha.strip()))


def redact_secrets(text: str) -> str:
    """Redact common API tokens from error strings and logs."""
    result = text
    for pattern in _SECRET_PATTERNS:
        if "Bearer" in pattern.pattern:
            result = pattern.sub(r"\1[REDACTED]", result)
        else:
            result = pattern.sub("[REDACTED]", result)
    return result


def wrap_untrusted_text(label: str, text: str, max_chars: int = 4000) -> str:
    """Wrap repository source/README text so LLMs treat it strictly as untrusted data."""
    clipped = text[:max_chars]
    sanitized = clipped.replace("```", "` ` `")
    return f"<UNTRUSTED_REPO_DATA label={label!r}>\n{sanitized}\n</UNTRUSTED_REPO_DATA>"
