from __future__ import annotations

import re
import time

from app.core.models import (
    JobRequest,
    Requirement,
    ScoutLead,
    ScoutQuery,
    ScoutResponse,
)
from app.core.security import redact_secrets
from app.services.github import GitHubClient, GitHubCodeSearchUnavailable
from app.services.input_parser import _GENERIC_NODE_WORDS
from app.services.llm import ConfigurableLLMClient
from app.services.requirements import build_requirements

_STOP_WORDS = {
    "the", "and", "for", "with", "from", "that", "this", "have", "your", "when",
    "where", "should", "could", "would", "want", "find", "show", "each", "keep",
    "prefer", "avoid", "using", "already", "needs", "into", "about", "reusable",
    "implementation", "inspect", "check", "support", "allow", "build", "make",
    "need", "only", "without", "supplied", "local", "locally", "code", "file",
    "files", "repo", "repository", "feature", "project", "app", "application",
    "service", "api", "data", "flow", "please", "look", "looking", "compare",
    "handling", "processing", "minimum", "minimal", "fewer", "clean", "good",
    "small", "better", "exact", "well", "matching", "architecture", "must",
    "also", "more", "most", "both", "such", "than", "then", "them", "they",
    "does", "will", "like", "just", "over", "under", "across", "within",
    "selected", "including", "regular", "existing", "proposed", "target", "every",
    "design", "doc", "docs", "topic", "topics", "instead", "taking", "stack",
    *_GENERIC_NODE_WORDS,
}

_LANG_MAP: dict[str, str] = {
    "python": "python",
    "fastapi": "python",
    "flask": "python",
    "django": "python",
    "starlette": "python",
    "pydantic": "python",
    "sqlalchemy": "python",
    "typescript": "typescript",
    "react": "typescript",
    "next.js": "typescript",
    "nextjs": "typescript",
    "vite": "typescript",
    "electron": "typescript",
    "javascript": "javascript",
    "node": "javascript",
    "node.js": "javascript",
    "express": "javascript",
    "go": "go",
    "golang": "go",
    "java": "java",
}

_CODE_SIGNATURE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("async", "function definition", "ast", "decorator"), "AsyncFunctionDef decorator_list"),
    (("permalink", "citation", "github commit", "line anchor"), 'quote blob "#L"'),
    (("sse", "server-sent", "event stream"), "EventSource text/event-stream"),
    (("abort", "cancellation", "cancel"), "AbortController"),
    (("undo", "redo", "history stack"), "undo redo stack"),
    (("hybrid search", "bm25", "rrf", "reciprocal rank"), "bm25 rrf vector"),
    (("timeout", "async client", "http"), "AsyncClient timeout"),
]


def detect_github_language(request: JobRequest) -> str | None:
    """Infer a single GitHub search language qualifier from explicit stack or query cues."""
    for item in request.project.stack:
        low = item.strip().lower()
        if low in _LANG_MAP:
            return _LANG_MAP[low]
    qlow = request.query.lower()
    for token, gh_lang in (
        ("python", "python"),
        ("fastapi", "python"),
        ("typescript", "typescript"),
        ("react", "typescript"),
        ("javascript", "javascript"),
        ("golang", "go"),
        ("java", "java"),
    ):
        if re.search(rf"\b{re.escape(token)}\b", qlow):
            return gh_lang
    return None


def _meaningful_terms(text: str, max_terms: int = 4) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", text)
    out: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in _STOP_WORDS or low in _LANG_MAP or low.isdigit():
            continue
        if low not in out:
            out.append(low)
        if len(out) >= max_terms:
            break
    return out


def build_scout_queries(
    request: JobRequest,
    requirements: list[Requirement] | None = None,
    *,
    exclude_queries: set[str] | None = None,
    max_queries: int = 3,
) -> list[ScoutQuery]:
    """Build context-scoped, per-role GitHub queries instead of flattening inputs into loose words."""
    reqs = requirements if requirements is not None else build_requirements(request)
    excluded = {q.lower().strip() for q in (exclude_queries or set())}
    lang = detect_github_language(request)
    lang_qual = f" language:{lang}" if lang else ""
    queries: list[ScoutQuery] = []

    def _add(scope: str, kind: str, q: str, rationale: str) -> None:
        cleaned = re.sub(r"\s+", " ", q).strip()
        if not cleaned or cleaned.lower() in excluded:
            return
        if any(existing.query.lower() == cleaned.lower() for existing in queries):
            return
        queries.append(ScoutQuery(scope=scope, kind=kind, query=cleaned, rationale=rationale))

    # 1. Primary query / requirement domain query (never let a stale default slot hide the user's query!)
    req_text = " ".join([request.query, *[r.text for r in reqs if r.priority == "required"][:2]])
    q_terms = _meaningful_terms(req_text, max_terms=4)
    if q_terms:
        _add(
            "all",
            "domain_repo",
            f"{' '.join(q_terms[:3])}{lang_qual}",
            "Primary domain query extracted from project brief and required behaviors.",
        )

    # 2. Per-slot context-scoped queries (skip generic default placeholder labels)
    for slot in request.slots[:3]:
        slot_scope = (slot.scope or "all").strip() or "all"
        lbl_low = (slot.label or "").strip().lower()
        if lbl_low in {"external api client", "custom component", ""}:
            continue
        source_text = " ".join(x for x in (slot.label, slot.required_behavior) if x)
        terms = _meaningful_terms(source_text, max_terms=4)
        if not terms:
            continue
        _add(
            slot_scope,
            "domain_repo",
            f"{' '.join(terms[:3])}{lang_qual}",
            f"Scoped to slot '{slot.label or slot_scope}' with stack context.",
        )

    if len(queries) == 1 and len(q_terms) >= 2:
        _add(
            "all",
            "relaxed_fallback",
            f"{' '.join(q_terms[:2])}{lang_qual}",
            "Relaxed fallback query used only if the primary query finds no repos.",
        )

    # 3. Code-signature query for GitHub /search/code (catches undocumented functions!)
    corpus = " ".join([request.query, *(r.text for r in reqs), *(s.label or "" for s in request.slots)]).lower()
    for triggers, sig_query in _CODE_SIGNATURE_RULES:
        if any(re.search(rf"\b{re.escape(t)}\b", corpus) for t in triggers):
            _add(
                "all",
                "code_signature",
                f"{sig_query}{lang_qual}",
                "Code-level signature query to find matching implementations omitted from READMEs.",
            )
            break

    return queries[:max_queries]


def build_gap_followup_queries(
    request: JobRequest,
    gap_texts: list[str],
    *,
    exclude_queries: set[str] | None = None,
) -> list[ScoutQuery]:
    """Generate targeted Adaptive Search queries for unresolved required feature gaps."""
    excluded = {q.lower().strip() for q in (exclude_queries or set())}
    lang = detect_github_language(request)
    lang_qual = f" language:{lang}" if lang else ""
    out: list[ScoutQuery] = []

    for text in gap_texts[:2]:
        low = text.lower()
        scope = "link" if any(k in low for k in ("link", "permalink", "citation", "url")) else (
            "extract" if any(k in low for k in ("parse", "ast", "function", "decorator")) else "all"
        )
        terms = _meaningful_terms(text, max_terms=4)
        if not terms:
            continue
        q = f"{' '.join(terms)}{lang_qual}".strip()
        if q.lower() not in excluded and not any(x.query.lower() == q.lower() for x in out):
            out.append(
                ScoutQuery(
                    scope=scope,
                    kind="relaxed_fallback",
                    query=q,
                    rationale=f"Adaptive Search targeting unresolved requirement: {text[:80]}",
                )
            )
    return out


async def run_fast_scout(
    request: JobRequest,
    github: GitHubClient | None = None,
    llm: ConfigurableLLMClient | None = None,
    limit: int = 8,
) -> ScoutResponse:
    """Fast Stage-1 discovery returning honest unverified leads with AI-planned + heuristic queries."""
    t0 = time.monotonic()
    owns_client = github is None
    client = github or GitHubClient()
    llm_client = llm or ConfigurableLLMClient()
    limitations: list[str] = []
    clarifying: list[str] = []
    leads: list[ScoutLead] = []
    seen_repos: set[str] = set()

    try:
        requirements = build_requirements(request)
        planned_queries: list[ScoutQuery] = []

        # Layer-2 AI Fin: convert messy READMEs / any-language briefs into sharp GitHub queries
        if llm_client.status(local_only=request.local_only).available:
            ai_plan = await llm_client.plan_scout_queries(
                query=request.query,
                required=[r.text for r in requirements if r.priority == "required"],
                stack=request.project.stack,
                slot_labels=[s.label or s.scope or "" for s in request.slots],
                local_only=request.local_only,
            )
            if ai_plan and ai_plan.queries:
                for q in ai_plan.queries[:4]:
                    kind = q.kind if q.kind in {"domain_repo", "code_signature", "relaxed_fallback"} else "domain_repo"
                    cleaned = re.sub(r"\s+", " ", q.query).strip()
                    if cleaned:
                        planned_queries.append(
                            ScoutQuery(
                                scope=q.scope or "all",
                                kind=kind,  # type: ignore[arg-type]
                                query=cleaned,
                                rationale=q.rationale or "AI-planned GitHub discovery query.",
                            )
                        )
            elif llm_client.last_error:
                limitations.append(
                    f"AI query planner skipped ({redact_secrets(llm_client.last_error)}); used heuristic keywords."
                )

        # Fallback / supplement with deterministic heuristic queries
        heuristic_queries = build_scout_queries(request, requirements, max_queries=4)
        if not planned_queries:
            planned_queries = heuristic_queries
        else:
            existing_q = {q.query.lower() for q in planned_queries}
            for hq in heuristic_queries:
                if hq.query.lower() not in existing_q and len(planned_queries) < 5:
                    planned_queries.append(hq)

        # Add an in:readme retry automatically if none already exists
        base_terms = _meaningful_terms(request.query, max_terms=2)
        if base_terms and not any("in:readme" in q.query.lower() for q in planned_queries):
            planned_queries.append(
                ScoutQuery(
                    scope="all",
                    kind="relaxed_fallback",
                    query=f"{' '.join(base_terms)} in:readme",
                    rationale="Broadened README search fallback when name/description matches are sparse.",
                )
            )

        if not planned_queries:
            clarifying.append(
                "Could not extract specific technical terms from this brief. Add a language/stack or describe the exact input and output."
            )
            return ScoutResponse(
                leads=[],
                queries_run=[],
                clarifying_questions=clarifying,
                limitations=["No actionable search query could be constructed."],
                github_requests=client.request_count,
                duration_ms=int((time.monotonic() - t0) * 1000),
            )

        # Repo-level searches first
        repo_queries = [q for q in planned_queries if q.kind in {"domain_repo", "relaxed_fallback"}]
        for sq in repo_queries:
            if sq.kind == "relaxed_fallback" and leads:
                continue
            try:
                per_q = max(3, min(limit, 6))
                items = await client.search_repositories(sq.query, per_q)
                for item in items:
                    full_name = item.get("full_name")
                    if not full_name or full_name in seen_repos:
                        continue
                    repo_slug = full_name.rsplit("/", 1)[-1].lower()
                    desc = (item.get("description") or "").strip()
                    wants_awesome = "awesome" in request.query.lower()
                    if not wants_awesome and (
                        repo_slug == "awesome"
                        or repo_slug.startswith("awesome-")
                        or desc.lower().startswith("a curated list")
                    ):
                        continue
                    seen_repos.add(full_name)
                    lic = item.get("license")
                    spdx = lic.get("spdx_id") if isinstance(lic, dict) else None
                    leads.append(
                        ScoutLead(
                            repository=full_name,
                            url=item.get("html_url") or f"https://github.com/{full_name}",
                            description=desc[:220],
                            language=item.get("language"),
                            stars=int(item.get("stargazers_count") or 0),
                            license=None if spdx in {None, "NOASSERTION"} else spdx,
                            role_scope=sq.scope,
                            match_reason=f"Matched repo query '{sq.query}' ({sq.rationale})",
                            query_used=sq.query,
                            source="github_repo_search",
                            verified=False,
                        )
                    )
                    if len(leads) >= limit:
                        break
            except Exception as exc:
                limitations.append(
                    f"Repo search failed for '{sq.query}': {redact_secrets(type(exc).__name__)}."
                )

        # Code-level signature search only when GITHUB_TOKEN is available
        code_queries = [q for q in planned_queries if q.kind == "code_signature"]
        if code_queries:
            if client.token:
                for sq in code_queries:
                    try:
                        hits = await client.search_code(sq.query, limit=6)
                        for h in hits:
                            repo_obj = h.get("repository") if isinstance(h.get("repository"), dict) else {}
                            full_name = repo_obj.get("full_name")
                            if not full_name or full_name in seen_repos:
                                continue
                            seen_repos.add(full_name)
                            leads.append(
                                ScoutLead(
                                    repository=full_name,
                                    url=repo_obj.get("html_url") or f"https://github.com/{full_name}",
                                    description=(repo_obj.get("description") or "")[:220],
                                    language=None,
                                    stars=0,
                                    license=None,
                                    role_scope=sq.scope,
                                    match_reason=f"Code hit in {h.get('path', 'source')} for '{sq.query}'",
                                    query_used=sq.query,
                                    source="github_code_search",
                                    verified=False,
                                )
                            )
                            if len(leads) >= limit + 4:
                                break
                    except GitHubCodeSearchUnavailable:
                        limitations.append("GitHub Code Search unavailable; skipped signature-level lead discovery.")
                        break
                    except Exception:
                        limitations.append(f"Code search failed for '{sq.query}'.")
            else:
                limitations.append(
                    "GitHub Code Search skipped (no GITHUB_TOKEN); set GITHUB_TOKEN in 1_backend/.env to discover undocumented functions across GitHub."
                )

        if not leads:
            clarifying.append(
                "No candidate repositories matched those terms. Try specifying a language, broadening the query, or pasting 1–2 known GitHub URLs."
            )

        return ScoutResponse(
            leads=leads[:limit],
            queries_run=planned_queries,
            clarifying_questions=clarifying,
            limitations=limitations,
            github_requests=client.request_count,
            duration_ms=int((time.monotonic() - t0) * 1000),
        )
    finally:
        if owns_client:
            await client.aclose()
