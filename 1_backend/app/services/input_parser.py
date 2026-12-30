from __future__ import annotations

import json
import re
from typing import Literal

from app.core.models import BlueprintSlot, ParsedInputResponse, ParseInputRequest
from app.core.security import normalize_github_repo

_KNOWN_STACK: list[tuple[str, str]] = [
    ("python", "Python"),
    ("fastapi", "FastAPI"),
    ("flask", "Flask"),
    ("django", "Django"),
    ("starlette", "Starlette"),
    ("pydantic", "Pydantic"),
    ("sqlalchemy", "SQLAlchemy"),
    ("postgresql", "PostgreSQL"),
    ("postgres", "PostgreSQL"),
    ("pgvector", "pgvector"),
    ("supabase", "Supabase"),
    ("sqlite", "SQLite"),
    ("redis", "Redis"),
    ("react", "React"),
    ("next.js", "Next.js"),
    ("nextjs", "Next.js"),
    ("typescript", "TypeScript"),
    ("javascript", "JavaScript"),
    ("tailwind", "Tailwind CSS"),
    ("vite", "Vite"),
    ("electron", "Electron"),
    ("node.js", "Node.js"),
    ("express", "Express"),
    ("fastify", "Fastify"),
    ("networkx", "NetworkX"),
    ("tree-sitter", "Tree-sitter"),
    ("docker", "Docker"),
    ("golang", "Go"),
    ("java", "Java"),
    ("rust", "Rust"),
]

_GENERIC_NODE_WORDS = {
    "node", "box", "step", "item", "part", "service", "processor",
    "component", "module", "handler", "worker", "helper", "system",
    "app", "a", "b", "c", "d", "x", "y", "z", "input", "output",
    "start", "end", "main", "core", "store",
}

_GITHUB_URL_RE = re.compile(r"https?://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
_OWNER_REPO_ONLY_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*(.*?)```", re.IGNORECASE | re.DOTALL)
_MERMAID_EDGE_RE = re.compile(
    r'^\s*([A-Za-z0-9_.-]+)(?:\s*[\[\(\{]+"?([^\]\)\}"]+)"?[\]\)\}]+)?\s*'
    r'(?:-->|---|==>|\-.->)\s*(?:\|([^|]+)\|\s*)?'
    r'([A-Za-z0-9_.-]+)(?:\s*[\[\(\{]+"?([^\]\)\}"]+)"?[\]\)\}]+)?\s*$'
)
_MERMAID_NODE_DEF_RE = re.compile(
    r'^\s*([A-Za-z0-9_.-]+)\s*[\[\(\{]+"?([^\]\)\}"]+)"?[\]\)\}]+$'
)
_INLINE_ARROW_RE = re.compile(r"\s*(?:->|→|=>)\s*")
_PATH_TOKEN_RE = re.compile(r"`([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]*)`")


def _clean_label(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().strip('"\'')).strip()[:90]


def _strip_md_noise(text: str) -> str:
    """Strip Markdown image/badge links, empty anchor links, inline HTML tags, and emphasis markers."""
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    cleaned = re.sub(r"!\[[^\]]*\]", "", cleaned)
    # Unwrap markdown links: [label](url) -> label (empty badge/anchor links become "")
    cleaned = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    return _clean_label(cleaned)


def _slug_scope(label: str) -> str:
    low = label.lower()
    if any(re.search(rf"\b{re.escape(w)}\b", low) for w in ("ui", "react", "frontend", "view", "browser", "dashboard", "canvas", "component")):
        return "view"
    if any(re.search(rf"\b{re.escape(w)}\b", low) for w in ("link", "permalink", "citation", "url", "anchor")):
        return "link"
    if any(re.search(rf"\b{re.escape(w)}\b", low) for w in ("parse", "parser", "ast", "extract", "span", "scan", "symbol", "tree-sitter")):
        return "extract"
    slug = re.sub(r"[^a-z0-9]+", "_", low).strip("_")
    parts = [p for p in slug.split("_") if p][:2]
    return "_".join(parts) or "all"


def _detect_stack(text: str) -> list[str]:
    low = text.lower()
    found: list[str] = []
    for needle, label in _KNOWN_STACK:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(needle)}(?![A-Za-z0-9])", low):
            if label not in found:
                found.append(label)
    if re.search(r"\bgo\b", text) and "Go" not in found:
        # Capitalized "Go" avoids matching English verb "go".
        found.append("Go")
    return found


def _extract_repos(text: str) -> list[str]:
    repos: list[str] = []
    for match in _GITHUB_URL_RE.findall(text):
        norm = normalize_github_repo(match)
        if norm and norm not in repos:
            repos.append(norm)
    return repos


def _extract_modules(text: str) -> list[str]:
    mods: list[str] = []
    for raw in _PATH_TOKEN_RE.findall(text):
        if raw.startswith("http") or "://" in raw:
            continue
        top = raw.split("/")[0] + "/"
        if top not in mods and len(top) <= 40:
            mods.append(top)
    return mods[:8]


def _parse_mermaid(block: str) -> tuple[list[BlueprintSlot], list[dict[str, str]], str]:
    labels: dict[str, str] = {}
    edges: list[dict[str, str]] = []
    order: list[str] = []

    def _remember(node_id: str, lbl: str | None = None) -> None:
        if node_id.lower() in {"flowchart", "graph", "subgraph", "end", "style", "classdef", "linkstyle", "td", "lr", "rl", "bt", "tb"}:
            return
        if node_id not in order:
            order.append(node_id)
        if lbl:
            labels[node_id] = _clean_label(lbl)
        elif node_id not in labels:
            labels[node_id] = _clean_label(node_id.replace("_", " "))

    _arrow_split_re = re.compile(r"\s*(?:-->|---|==>|\-.->)(?:\s*\|([^|]+)\|)?\s*")
    _node_token_re = re.compile(r'^([A-Za-z0-9_.-]+)(?:\s*[\[\(\{]+"?([^\]\)\}"]+)"?[\]\)\}]+)?$')

    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%%") or line.lower().startswith(("flowchart ", "graph ", "subgraph ", "end", "classdef ", "class ", "style ", "linkstyle ")):
            continue
        if _arrow_split_re.search(line):
            parts = _arrow_split_re.split(line)
            # parts alternates: node0, edgeLabel0, node1, edgeLabel1, node2, ...
            parsed_nodes: list[tuple[str, str | None]] = []
            edge_labels: list[str] = []
            for idx_p, part in enumerate(parts):
                if idx_p % 2 == 1:
                    edge_labels.append(_clean_label(part or ""))
                else:
                    m_tok = _node_token_re.match(part.strip())
                    if m_tok:
                        nid, nlbl = m_tok.groups()
                        _remember(nid, nlbl)
                        parsed_nodes.append((nid, nlbl))
            for idx_n in range(len(parsed_nodes) - 1):
                edges.append(
                    {
                        "from": parsed_nodes[idx_n][0],
                        "to": parsed_nodes[idx_n + 1][0],
                        "label": edge_labels[idx_n] if idx_n < len(edge_labels) else "",
                    }
                )
            continue
        m_node = _MERMAID_NODE_DEF_RE.match(line)
        if m_node:
            nid, nlbl = m_node.groups()
            _remember(nid, nlbl)

    slots: list[BlueprintSlot] = []
    used_scopes: set[str] = set()
    for idx, nid in enumerate(order[:8], 1):
        lbl = labels.get(nid, nid)
        base_scope = _slug_scope(lbl)
        scope = base_scope
        if scope in used_scopes and scope not in {"all"}:
            scope = f"{base_scope}_{idx}"
        used_scopes.add(scope)

        upstream = [labels.get(e["from"], e["from"]) for e in edges if e["to"] == nid]
        downstream = [labels.get(e["to"], e["to"]) for e in edges if e["from"] == nid]
        context_parts = []
        if upstream:
            context_parts.append(f"receives from {', '.join(upstream[:2])}")
        if downstream:
            context_parts.append(f"feeds {', '.join(downstream[:2])}")
        req_note = f"{lbl} ({'; '.join(context_parts)})." if context_parts else ""

        slots.append(
            BlueprintSlot(
                id=f"slot-{nid}",
                scope=scope,
                label=lbl,
                target_path=None,
                required_behavior=req_note or None,
            )
        )

    flow_parts = []
    for e in edges[:10]:
        a = labels.get(e["from"], e["from"])
        b = labels.get(e["to"], e["to"])
        flow_parts.append(f"{a} -[{e['label']}]-> {b}" if e["label"] else f"{a} -> {b}")
    data_flow = "; ".join(flow_parts) if flow_parts else " -> ".join(labels.get(n, n) for n in order[:8])
    return slots, edges, data_flow


def _build_clarifying_questions(
    slots: list[BlueprintSlot],
    stack: list[str],
    required: list[str],
    query: str,
) -> list[str]:
    questions: list[str] = []
    if not stack:
        questions.append("Which programming language or stack should candidates target (e.g., Python/FastAPI, TypeScript/React, Go, Java)?")
    if slots:
        generic_count = sum(
            1
            for s in slots
            if not set(re.findall(r"[a-z]+", (s.label or "").lower())) - _GENERIC_NODE_WORDS
        )
        if generic_count >= max(1, len(slots) // 2) and len(required) == 0:
            questions.append(
                "Some diagram nodes look generic (e.g., Service/Processor/Store). What exact data enters and leaves each step?"
            )
    if len(query.split()) < 4 and not required and not slots:
        questions.append("What concrete input, output, or constraint must the matching repository satisfy?")
    return questions[:3]


def _parse_json_content(raw: str) -> ParsedInputResponse:
    warnings: list[str] = []
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("JSON input must be an object.")

    # Handle examples/source-citations.json wrapper ({ request: { ... } })
    req_obj = data["request"] if isinstance(data.get("request"), dict) else data

    # Handle graph JSON ({ nodes: [...], edges: [...] }) such as React Flow / TraceFlow_map
    if isinstance(data.get("nodes"), list):
        nodes = data["nodes"]
        raw_edges = data.get("edges") if isinstance(data.get("edges"), list) else []
        id_to_label: dict[str, str] = {}
        slots: list[BlueprintSlot] = []
        used_scopes: set[str] = set()
        edges: list[dict[str, str]] = []

        for e in raw_edges[:20]:
            if isinstance(e, dict):
                src = str(e.get("source") or e.get("from") or "")
                dst = str(e.get("target") or e.get("to") or "")
                if src and dst:
                    edges.append({"from": src, "to": dst, "label": _clean_label(str(e.get("label") or ""))})

        for idx, n in enumerate(nodes[:8], 1):
            if not isinstance(n, dict):
                continue
            nid = str(n.get("id") or f"node_{idx}")
            lbl_raw = (
                (n.get("data", {}) if isinstance(n.get("data"), dict) else {}).get("label")
                or n.get("label")
                or n.get("name")
                or nid
            )
            lbl = _clean_label(str(lbl_raw))
            id_to_label[nid] = lbl
            base_scope = _slug_scope(lbl)
            scope = base_scope if base_scope not in used_scopes else f"{base_scope}_{idx}"
            used_scopes.add(scope)
            target_path = (
                (n.get("data", {}) if isinstance(n.get("data"), dict) else {}).get("path")
                or n.get("path")
                or n.get("target_path")
            )
            slots.append(
                BlueprintSlot(
                    id=f"slot-{nid}",
                    scope=scope,
                    label=lbl,
                    target_path=str(target_path) if target_path else None,
                )
            )

        if len(nodes) > 8:
            warnings.append(f"Graph had {len(nodes)} nodes; imported the first 8 as Flow & Plan slots.")

        flow_parts = [
            f"{id_to_label.get(e['from'], e['from'])} -> {id_to_label.get(e['to'], e['to'])}"
            for e in edges[:10]
        ]
        all_labels = " ".join(s.label or "" for s in slots)
        stack = _detect_stack(raw)
        query = str(req_obj.get("query") or f"Find reusable components matching architecture: {', '.join((s.label or '') for s in slots[:5])}").strip()
        required = [str(x).strip() for x in (req_obj.get("required") or []) if str(x).strip()]
        preferred = [str(x).strip() for x in (req_obj.get("preferred") or []) if str(x).strip()]
        repos = _extract_repos(raw)
        clarifying = _build_clarifying_questions(slots, stack, required, f"{query} {all_labels}")
        return ParsedInputResponse(
            detected_format="json",
            query=query,
            required=required,
            preferred=preferred,
            stack=stack,
            modules=_extract_modules(raw),
            repositories=repos,
            data_flow="; ".join(flow_parts),
            slots=slots,
            edges=edges,
            clarifying_questions=clarifying,
            warnings=warnings,
        )

    # Standard JobRequest or partial JSON spec
    project = req_obj.get("project") if isinstance(req_obj.get("project"), dict) else {}
    query = str(req_obj.get("query") or req_obj.get("description") or req_obj.get("name") or "").strip()
    required = [str(x).strip() for x in (req_obj.get("required") or req_obj.get("requirements") or []) if str(x).strip()]
    preferred = [str(x).strip() for x in (req_obj.get("preferred") or []) if str(x).strip()]
    stack = [str(x).strip() for x in (project.get("stack") or req_obj.get("stack") or []) if str(x).strip()]
    if not stack:
        stack = _detect_stack(raw)
    modules = [str(x).strip() for x in (project.get("modules") or req_obj.get("modules") or []) if str(x).strip()]
    data_flow = str(project.get("data_flow") or req_obj.get("data_flow") or "").strip()
    repos = []
    for item in req_obj.get("repositories") or []:
        norm = normalize_github_repo(str(item))
        if norm and norm not in repos:
            repos.append(norm)
    for r in _extract_repos(raw):
        if r not in repos:
            repos.append(r)
    slots: list[BlueprintSlot] = []
    for s in req_obj.get("slots") or []:
        if isinstance(s, dict):
            slots.append(BlueprintSlot.model_validate(s))

    # Support package.json nicely (extract name/description/deps as context)
    if not req_obj.get("query") and not req_obj.get("description") and isinstance(data.get("dependencies"), dict):
        dep_names = list(data["dependencies"].keys())[:8]
        query = f"Find compatible alternatives or upgrades for {data.get('name', 'this project')} using {', '.join(dep_names)}."
        warnings.append("Detected package.json-like manifest; extracted dependency names as search context.")

    if not query:
        query = "Inspect and find reusable implementations matching the supplied JSON specification."
        warnings.append("No explicit 'query' field found in JSON; generated a default summary.")

    clarifying = _build_clarifying_questions(slots, stack, required, query)
    return ParsedInputResponse(
        detected_format="json",
        query=query,
        required=required,
        preferred=preferred,
        stack=stack,
        modules=modules,
        repositories=repos,
        data_flow=data_flow,
        slots=slots,
        clarifying_questions=clarifying,
        warnings=warnings,
    )


def _parse_markdown_or_text(raw: str, forced_format: Literal["markdown", "text", "mermaid"] | None = None) -> ParsedInputResponse:
    warnings: list[str] = []
    raw_repos = _extract_repos(raw)
    # In full READMEs / design docs, embedded github.com links are usually credits/dependencies
    # (e.g., face-api, node-qrcode) — don't auto-pin them as competing target repos!
    is_full_readme_like = len(raw.splitlines()) >= 12 and bool(re.search(r"(?m)^#{1,3}\s+", raw))
    if is_full_readme_like and len(raw_repos) > 1:
        repos: list[str] = []
        warnings.append(
            f"Skipped {len(raw_repos)} embedded GitHub link(s) inside README (likely credits/deps); paste any repo manually to pin it."
        )
    else:
        repos = raw_repos
    stack = _detect_stack(raw)
    modules = _extract_modules(raw)

    mermaid_blocks = _MERMAID_BLOCK_RE.findall(raw)
    slots: list[BlueprintSlot] = []
    edges: list[dict[str, str]] = []
    data_flow = ""

    if mermaid_blocks:
        slots, edges, data_flow = _parse_mermaid(mermaid_blocks[0])
        if len(mermaid_blocks) > 1:
            warnings.append(f"Found {len(mermaid_blocks)} Mermaid diagrams; imported the first diagram into Flow & Plan slots.")
    elif forced_format == "mermaid" or raw.lstrip().lower().startswith(("flowchart ", "graph ")):
        slots, edges, data_flow = _parse_mermaid(raw)

    # Remove Mermaid blocks and fenced code blocks when parsing prose & bullet requirements
    prose = _MERMAID_BLOCK_RE.sub("", raw)
    prose = re.sub(r"```.*?```", "", prose, flags=re.DOTALL)
    is_raw_mermaid = forced_format == "mermaid" or raw.lstrip().lower().startswith(("flowchart ", "graph "))
    if is_raw_mermaid and not mermaid_blocks:
        prose = ""
    required: list[str] = []
    preferred: list[str] = []
    section: str | None = None
    title = ""
    h1_headings: list[str] = []
    prose_lines: list[str] = []
    doc_warnings: list[str] = list(warnings)

    for raw_line in prose.splitlines():
        line = raw_line.strip()
        if not line or line == "---":
            continue
        if line.startswith("|"):
            # Skip Markdown tables from raw query prose so tables don't pollute search text
            continue
        if line.startswith("#"):
            heading = _strip_md_noise(line.lstrip("#").strip())
            hlow = heading.lower()
            if line.startswith("# "):
                if heading:
                    h1_headings.append(heading)
                if not title and heading and not re.match(r"^\d+\.\s", heading):
                    title = heading
            if any(k in hlow for k in ("require", "must", "constraint", "goal", "feature")):
                section = "required"
            elif any(k in hlow for k in ("prefer", "nice to have", "optional", "bonus")):
                section = "preferred"
            elif any(k in hlow for k in ("stack", "tech", "architecture")):
                section = "context"
            else:
                section = None
            continue

        bullet_match = re.match(r"^(?:[-*+]|\d+\.)\s+(.+)$", line)
        if bullet_match:
            item = _clean_label(re.sub(r"\*\*([^*]+)\*\*", r"\1", bullet_match.group(1)))
            if not item:
                continue
            low = item.lower()
            if section == "preferred" or any(w in low for w in ("prefer ", "ideally", "nice to have", "when possible")):
                if len(preferred) < 8:
                    preferred.append(item)
            elif section == "required" or any(w in low for w in ("must ", "require", "support ", "keep ", "without ", "local-only")):
                if len(required) < 10:
                    required.append(item)
            else:
                prose_lines.append(item)
            continue

        # Detect inline arrow flows like "API -> Parser -> Citation"
        if not data_flow and len(_INLINE_ARROW_RE.split(line)) >= 3:
            parts = [_clean_label(p) for p in _INLINE_ARROW_RE.split(line) if p.strip()]
            data_flow = " -> ".join(parts)
            if not slots:
                used: set[str] = set()
                for idx, part in enumerate(parts[:8], 1):
                    base_scope = _slug_scope(part)
                    scope = base_scope if base_scope not in used else f"{base_scope}_{idx}"
                    used.add(scope)
                    slots.append(BlueprintSlot(id=f"slot-{idx}", scope=scope, label=part))
                    if idx > 1:
                        edges.append({"from": f"{idx - 1}", "to": f"{idx}", "label": ""})
            continue

        cleaned_prose = _strip_md_noise(line)
        cleaned_prose = re.sub(r"^(?:yes|yeah|sure|ok(?:ay)?),?\s+(?:exactly|definitely|right)\.?\s*", "", cleaned_prose, flags=re.IGNORECASE).strip()
        if cleaned_prose:
            prose_lines.append(cleaned_prose)

    # For multi-section design docs (like parameter.md) without explicit bullets, note it clearly
    if h1_headings and not required and not preferred and not slots:
        topic_labels = [re.sub(r"^\d+\.\s*", "", h) for h in h1_headings[:3] if not any(w in h.lower() for w in ("json", "proposed", "major", "lifecycle", "innovation"))]
        query_prefix = f"{', '.join(topic_labels)}." if topic_labels else ""
        doc_warnings.append("Detected a design/reference Markdown doc without explicit Required/Preferred bullets — review and tighten the query before searching.")
    else:
        query_prefix = title

    query_parts = ([query_prefix] if query_prefix else []) + prose_lines[:3]
    query = _clean_label(" ".join(query_parts)) if query_parts else ""
    if not query:
        if slots:
            query = f"Find reusable implementations matching: {', '.join((s.label or '') for s in slots[:5])}."
        elif repos:
            query = f"Inspect {', '.join(repos[:2])} for architecture, capabilities, dependencies, and local-only safety."
        else:
            query = raw.strip()[:240]

    detected: Literal["markdown", "text", "mermaid"]
    if forced_format:
        detected = forced_format
    elif mermaid_blocks and len(prose_lines) == 0 and not title:
        detected = "mermaid"
    elif re.search(r"(?m)^#{1,6}\s+|^[-*+]\s+", raw) or mermaid_blocks:
        detected = "markdown"
    else:
        detected = "text"

    clarifying = _build_clarifying_questions(slots, stack, required, query)
    return ParsedInputResponse(
        detected_format=detected,
        query=query,
        required=required,
        preferred=preferred,
        stack=stack,
        modules=modules,
        repositories=repos,
        data_flow=data_flow,
        slots=slots,
        edges=edges,
        clarifying_questions=clarifying,
        warnings=doc_warnings,
    )


def parse_user_input(req: ParseInputRequest) -> ParsedInputResponse:
    """Deterministically normalize plain text, Markdown+Mermaid, JSON/graphs, or GitHub URLs into JobRequest fields."""
    raw = req.content.strip()
    ext = (req.filename or "").lower().rsplit(".", 1)[-1] if req.filename and "." in req.filename else ""
    hint = req.format_hint

    # Single bare GitHub URL or owner/repo shorthand
    if hint == "repo_url" or (
        hint == "auto"
        and len(raw.splitlines()) == 1
        and (_GITHUB_URL_RE.fullmatch(raw) or _OWNER_REPO_ONLY_RE.fullmatch(raw))
    ):
        norm = normalize_github_repo(raw)
        if norm:
            return ParsedInputResponse(
                detected_format="repo_url",
                query=f"Inspect {norm} for core architecture, capabilities, dependencies, license evidence, and outbound network calls.",
                repositories=[norm],
                clarifying_questions=[
                    f"Which specific feature or file inside {norm} do you want to evaluate or compare against alternatives?"
                ],
            )

    if hint == "json" or (hint == "auto" and (ext == "json" or (raw.startswith("{") and raw.endswith("}")))):
        try:
            return _parse_json_content(raw)
        except Exception as exc:
            parsed = _parse_markdown_or_text(raw, forced_format="text")
            parsed.warnings.insert(0, f"Could not parse as JSON ({exc}); fell back to plain-text parsing.")
            return parsed

    if hint == "mermaid" or (hint == "auto" and (ext in {"mmd", "mermaid"} or raw.lower().startswith(("flowchart ", "graph ")))):
        return _parse_markdown_or_text(raw, forced_format="mermaid")

    if hint == "markdown" or ext in {"md", "markdown"}:
        return _parse_markdown_or_text(raw, forced_format="markdown")

    return _parse_markdown_or_text(raw)
