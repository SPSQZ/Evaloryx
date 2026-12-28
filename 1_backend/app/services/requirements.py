from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.core.models import JobRequest, Requirement

if TYPE_CHECKING:
    from app.services.llm import ConfigurableLLMClient

_ROLE_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    ("view", ("react", "frontend", "ui", "component", "results view", "tsx")),
    (
        "extract",
        ("ast", "parse", "parser", "decorator", "decorators", "span", "spans", "function definition", "function definitions", "regular and async"),
    ),
    ("link", ("permalink", "citation", "github commit", "anchor", "blob", "link")),
]

_GLOBAL_PATTERNS: tuple[str, ...] = (
    "local",
    "locally",
    "offline",
    "standard library",
    "stdlib",
    "without cloning",
    "without uploading",
    "no network",
    "all components",
)

_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "async": ("AsyncFunctionDef", "async def", "AsyncClient", "await", "asyncio"),
    "function": ("FunctionDef", "spans", "signature", "def "),
    "decorator": ("decorator_list", "@", "decorator"),
    "citation": ("permalink", "quote", "blob", "#L"),
    "permalink": ("blob", "quote", "url", "#L"),
    "client": ("AsyncClient", "Client", "send", "request", "transport"),
    "http": ("request", "response", "client", "fetch", "send"),
    "auth": ("verify", "token", "signer", "jwt", "header"),
    "serialize": ("loads", "dumps", "serializer", "json", "parse"),
    "json": ("loads", "dumps", "parse", "stringify"),
    "cache": ("sqlite", "index", "ttl", "store"),
    "retry": ("backoff", "Retry-After", "attempts"),
}


def infer_scope(text: str, project_modules: list[str] | None = None) -> str:
    """Infer a concise role scope ('extract', 'link', 'view', or 'all') from requirement text."""
    lowered = text.lower()
    if any(re.search(rf"\b{re.escape(tok)}\b", lowered) for tok in _GLOBAL_PATTERNS):
        return "all"
    for scope, keywords in _ROLE_PATTERNS:
        if any(re.search(rf"\b{re.escape(kw)}\b", lowered) for kw in keywords):
            return scope
    if project_modules:
        for mod in project_modules:
            if "frontend" in mod.lower() and any(
                re.search(rf"\b{re.escape(w)}\b", lowered) for w in ("ui", "page", "button")
            ):
                return "view"
    return "all"


def _extract_io_constraints(text: str) -> tuple[list[str], list[str], list[str]]:
    lowered = text.lower()
    inputs: list[str] = []
    outputs: list[str] = []
    constraints: list[str] = []

    if "source" in lowered or "python" in lowered:
        inputs.append("Python source text")
    if "commit" in lowered or "path" in lowered:
        inputs.append("Repository identifier, commit SHA, and file path")
    if "line" in lowered or "decorator" in lowered:
        outputs.append("1-based inclusive start and end line numbers")
    if "link" in lowered or "permalink" in lowered or "url" in lowered:
        outputs.append("Revision-pinned GitHub permalink")
    if "local" in lowered or "upload" in lowered:
        constraints.append("No remote source upload or execution")
    if "async" in lowered:
        constraints.append("Must support async definitions")
    if "standard library" in lowered or "stdlib" in lowered:
        constraints.append("Prefer Python standard library")
    return inputs, outputs, constraints


def build_requirements(request: JobRequest) -> list[Requirement]:
    """Convert a JobRequest into atomic, scoped requirements distinguishing user vs control vs assumption."""
    items: list[Requirement] = []
    r_idx = 1
    p_idx = 1

    for text in request.required:
        scope = infer_scope(text, request.project.modules)
        ins, outs, cons = _extract_io_constraints(text)
        items.append(
            Requirement(
                id=f"R{r_idx}",
                scope=scope,
                text=text.strip(),
                priority="required",
                origin="user",
                inputs=ins,
                outputs=outs,
                constraints=cons,
            )
        )
        r_idx += 1

    for text in request.preferred:
        scope = infer_scope(text, request.project.modules)
        ins, outs, cons = _extract_io_constraints(text)
        items.append(
            Requirement(
                id=f"P{p_idx}",
                scope=scope,
                text=text.strip(),
                priority="preferred",
                origin="user",
                inputs=ins,
                outputs=outs,
                constraints=cons,
            )
        )
        p_idx += 1

    for slot in request.slots:
        if slot.required_behavior:
            ins, outs, cons = _extract_io_constraints(slot.required_behavior)
            items.append(
                Requirement(
                    id=f"R{r_idx}",
                    scope=slot.scope or "all",
                    text=slot.required_behavior.strip(),
                    priority="required",
                    origin="user",
                    inputs=ins,
                    outputs=outs,
                    constraints=cons,
                )
            )
            r_idx += 1

    if not items:
        clauses = [
            c.strip()
            for c in re.split(
                r"(?<=[.;])\s+|\band\b(?=\s+(?:include|keep|prefer|link|show|find|support|trace))",
                request.query,
                flags=re.IGNORECASE,
            )
            if len(c.strip()) >= 6
        ]
        if not clauses:
            clauses = [request.query.strip()]

        for idx, clause in enumerate(clauses):
            lowered = clause.lower()
            is_pref = any(tok in lowered for tok in ("prefer", "when possible", "ideally", "nice to have"))
            scope = infer_scope(clause, request.project.modules)
            ins, outs, cons = _extract_io_constraints(clause)
            origin = "user" if idx == 0 else "assumption"
            if is_pref:
                items.append(
                    Requirement(
                        id=f"P{p_idx}",
                        scope=scope,
                        text=clause,
                        priority="preferred",
                        origin=origin,
                        inputs=ins,
                        outputs=outs,
                        constraints=cons,
                    )
                )
                p_idx += 1
            else:
                items.append(
                    Requirement(
                        id=f"R{r_idx}",
                        scope=scope,
                        text=clause,
                        priority="required",
                        origin=origin,
                        inputs=ins,
                        outputs=outs,
                        constraints=cons,
                    )
                )
                r_idx += 1

    if request.local_only and not any("local" in r.text.lower() for r in items if r.priority == "required"):
        items.append(
            Requirement(
                id=f"R{r_idx}",
                scope="all",
                text="Keep supplied source local and avoid sending repository contents to remote services.",
                priority="required",
                origin="control",
                constraints=["local_only=True control active"],
            )
        )

    return items


def generate_search_queries(
    request: JobRequest,
    requirements: list[Requirement],
    extra_terms: list[str] | None = None,
) -> list[str]:
    """Produce targeted code-search keywords, semantic synonyms, and likely identifiers."""
    corpus = " ".join([request.query, *(r.text for r in requirements)]).lower()
    queries: list[str] = []

    is_js_ts = any(tok in " ".join([corpus, *request.project.stack]).lower() for tok in ("typescript", "javascript", "vite", "electron", "react", "node"))
    for trigger, expansions in _SYNONYM_MAP.items():
        if re.search(rf"\b{re.escape(trigger)}\b", corpus):
            # Avoid injecting Python-only JSON serializer terms into TS/JS searches
            if trigger in {"json", "serialize"} and is_js_ts:
                picked = ("parse", "stringify", "JSON")
            else:
                picked = expansions[:3]
            for exp in picked:
                if exp not in queries:
                    queries.append(exp)

    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_]{3,}", request.query)
    stop = {
        "that", "this", "with", "from", "have", "your", "when", "where", "should",
        "could", "would", "want", "find", "show", "each", "keep", "prefer", "avoid",
        "using", "already", "needs", "into", "about", "reusable", "python", "implementation",
        "inspect", "check", "support",
    }
    keywords = [t for t in tokens if t.lower() not in stop]
    if keywords:
        queries.append(" ".join(keywords[:4]))
        for kw in keywords[:4]:
            queries.append(kw)

    for term in extra_terms or []:
        cleaned = term.strip()
        if cleaned and cleaned not in queries:
            queries.append(cleaned)

    deduped: list[str] = []
    for q in queries:
        if q not in deduped:
            deduped.append(q)
    return deduped[:12]


async def build_requirements_and_queries(
    request: JobRequest,
    llm: ConfigurableLLMClient | None = None,
) -> tuple[list[Requirement], list[str]]:
    """Build deterministic requirements and optionally enrich search/assumptions via LLM."""
    items = build_requirements(request)
    extra_terms: list[str] = []

    if llm is not None and llm.status(local_only=request.local_only).available:
        plan = await llm.decompose_requirements(
            query=request.query,
            required=request.required,
            preferred=request.preferred,
            project_stack=request.project.stack,
            data_flow=request.project.data_flow,
            local_only=request.local_only,
        )
        if plan is not None:
            extra_terms.extend(plan.search_terms)
            existing_texts = {r.text.lower() for r in items}
            r_next = sum(1 for r in items if r.priority == "required") + 1
            p_next = sum(1 for r in items if r.priority == "preferred") + 1
            # Only add genuinely distinct AI-inferred assumptions when user gave minimal explicit rules
            if len(request.required) < 2:
                for sugg in plan.requirements[:3]:
                    norm = sugg.text.strip()
                    if not norm or norm.lower() in existing_texts:
                        continue
                    existing_texts.add(norm.lower())
                    if sugg.priority == "preferred":
                        items.append(
                            Requirement(
                                id=f"P{p_next}",
                                scope=sugg.scope if sugg.scope in {"extract", "link", "view", "all"} else infer_scope(norm),
                                text=norm,
                                priority="preferred",
                                origin="assumption",
                                inputs=sugg.inputs,
                                outputs=sugg.outputs,
                                constraints=sugg.constraints,
                            )
                        )
                        p_next += 1
                    else:
                        items.append(
                            Requirement(
                                id=f"R{r_next}",
                                scope=sugg.scope if sugg.scope in {"extract", "link", "view", "all"} else infer_scope(norm),
                                text=norm,
                                priority="required",
                                origin="assumption",
                                inputs=sugg.inputs,
                                outputs=sugg.outputs,
                                constraints=sugg.constraints,
                            )
                        )
                        r_next += 1

    queries = generate_search_queries(request, items, extra_terms=extra_terms)
    return items, queries
