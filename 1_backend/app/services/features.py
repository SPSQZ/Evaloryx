from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field

from app.analysis.call_graph import CrossFileTrace
from app.analysis.manifest import ManifestInfo
from app.analysis.python_ast import PythonFileAnalysis, Symbol
from app.analysis.treesitter_analyzer import MultiLangSymbol, TSFileAnalysis
from app.analysis.ts_call_graph import _JS_TS_BUILTINS
from app.core.models import (
    ArchitectureNode,
    BuildVsReuseOption,
    Candidate,
    CandidateFinding,
    DependencyItem,
    DependencyRiskSummary,
    Discovery,
    FeatureGapItem,
    InterfaceConnection,
    JobRequest,
    PerformanceComparison,
    ProposedStep,
    Requirement,
    SourceRecord,
)

STDLIB_MODULES = sys.stdlib_module_names


@dataclass
class AnalyzedCandidateContext:
    candidate: Candidate
    python_files: dict[str, PythonFileAnalysis]
    manifests: list[ManifestInfo]
    sources: list[SourceRecord]
    primary_symbol: Symbol | MultiLangSymbol | None
    trace: CrossFileTrace | None
    readme_text: str
    scope: str
    ts_files: dict[str, TSFileAnalysis] = field(default_factory=dict)
    is_ts_js: bool = False
    emits_line_convention: str | None = None  # "one_based_inclusive" | "zero_based_half_open"
    expects_line_convention: str | None = None
    supports_async: bool | None = None
    includes_decorators: bool | None = None
    uses_stdlib_only: bool | None = None
    has_network_upload: bool = False
    network_evidence_sources: list[str] | None = None


def evaluate_candidate_findings(
    ctx: AnalyzedCandidateContext,
    requirements: list[Requirement],
) -> tuple[list[CandidateFinding], list[Discovery]]:
    """Deterministically evaluate requirements against AST, call graph, and README claims."""
    findings: list[CandidateFinding] = []
    discoveries: list[Discovery] = []
    doc_sources = [s.id for s in ctx.sources if s.kind == "doc"]
    code_sources = [s.id for s in ctx.sources if s.kind == "code"]

    readme_lower = ctx.readme_text.lower()
    claims_local = any(
        phrase in readme_lower
        for phrase in ("local", "never leaves", "offline", "no upload", "stays on your machine")
    )

    if ctx.has_network_upload and claims_local and doc_sources and (ctx.network_evidence_sources or code_sources):
        ev_ids = list(dict.fromkeys([*doc_sources[:1], *(ctx.network_evidence_sources or code_sources[:2])]))
        call_chain = []
        if ctx.trace:
            call_chain = [f"{p}:{sym}" for p, sym in ctx.trace.visited_nodes]
        discoveries.append(
            Discovery(
                kind="contradiction",
                candidate_id=ctx.candidate.id,
                reason="Documentation claims local-only processing, but inspected source calls a network endpoint.",
                sources=ev_ids,
                symbol=ctx.primary_symbol.name if ctx.primary_symbol else None,
                visibility="internal" if (ctx.primary_symbol and ctx.primary_symbol.is_internal) else "public",
                call_path=call_chain,
            )
        )

    if ctx.primary_symbol and ctx.sources and not ctx.has_network_upload:
        sym_name = ctx.primary_symbol.name.lower()
        readme_mentions_symbol = sym_name in readme_lower
        readme_mentions_async = "async" in readme_lower or "decorator" in readme_lower or "permalink" in readme_lower
        has_undocumented_async = ctx.primary_symbol.is_async and "async" not in readme_lower
        has_decorators = bool(getattr(ctx.primary_symbol, "decorators", []))
        if doc_sources and not readme_mentions_symbol and (
            ctx.includes_decorators
            or (ctx.scope == "extract" and not readme_mentions_async)
            or has_undocumented_async
            or has_decorators
        ):
            target_src = [s.id for s in ctx.sources if s.symbol == ctx.primary_symbol.name] or code_sources[:1]
            call_path = (
                [f"{p}:{s}" for p, s in ctx.trace.visited_nodes]
                if ctx.trace and ctx.trace.visited_nodes
                else ([f"{ctx.candidate.entry.path}:{ctx.primary_symbol.name}"] if ctx.candidate.entry else [])
            )
            discoveries.append(
                Discovery(
                    kind="hidden",
                    candidate_id=ctx.candidate.id,
                    reason=(
                        f"README omits '{ctx.primary_symbol.name}' in {ctx.candidate.entry.path if ctx.candidate.entry else 'source'}, "
                        "which provides relevant inspected behavior."
                    ),
                    sources=list(dict.fromkeys([*doc_sources[:1], *target_src])),
                    symbol=ctx.primary_symbol.name,
                    visibility="internal" if ctx.primary_symbol.is_internal else "public",
                    call_path=call_path,
                )
            )

    for req in requirements:
        if ctx.scope != "all" and req.scope not in {"all", ctx.scope}:
            continue
        rtext = req.text.lower()

        # 1. Local processing / no upload constraint
        if any(k in rtext for k in ("local", "upload", "without cloning", "offline")):
            if ctx.has_network_upload:
                ev = ctx.network_evidence_sources or code_sources[:2]
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="contradicted",
                        reason="Inspected call path reaches an outbound HTTP/network call.",
                        sources=ev,
                        evidence_type="observation",
                    )
                )
            elif ctx.primary_symbol is not None and code_sources:
                declared_pkgs = {
                    re.sub(r"[-_.]+", "-", k.lower())
                    for m in ctx.manifests
                    for k in (*m.required_packages.keys(), *m.optional_packages.keys())
                }
                unavail_reasons = [
                    str(u.get("reason", ""))
                    for u in (ctx.trace.unresolved_calls if ctx.trace else [])
                    if "unavailable" in str(u.get("reason", "")).lower()
                ]
                if unavail_reasons:
                    ext_mods: list[str] = []
                    unknown_helper = False
                    for reason in unavail_reasons:
                        m_mod = re.search(r"['\"]([^'\"]+)['\"]", reason)
                        root_mod = re.sub(r"[-_.]+", "-", (m_mod.group(1).split(".")[0]).lower()) if m_mod else ""
                        if root_mod and root_mod in declared_pkgs:
                            ext_mods.append(m_mod.group(1))
                        else:
                            unknown_helper = True
                    if ext_mods and not unknown_helper:
                        preview = ", ".join(dict.fromkeys(ext_mods[:4]))
                        findings.append(
                            CandidateFinding(
                                requirement_id=req.id,
                                verdict="unknown",
                                reason=(
                                    f"No direct network sink in entry file; calls delegate to declared "
                                    f"external dependency ({preview}) outside this repository."
                                ),
                                sources=code_sources[:1],
                                evidence_type="unknown",
                            )
                        )
                    else:
                        findings.append(
                            CandidateFinding(
                                requirement_id=req.id,
                                verdict="unknown",
                                reason="No network calls seen in entry file, but an imported helper could not be inspected.",
                                sources=code_sources[:1],
                                evidence_type="unknown",
                            )
                        )
                else:
                    findings.append(
                        CandidateFinding(
                            requirement_id=req.id,
                            verdict="supported",
                            reason="Inspected functions only process local inputs with no outbound network or exec sinks.",
                            sources=code_sources[:1],
                            evidence_type="observation",
                        )
                    )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="No inspectable code implementation was available to verify local processing.",
                        sources=doc_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 2a. Regular and async Python function extraction (AST parser check)
        if any(k in rtext for k in ("function definition", "function definitions", "regular and async", "asyncfunctiondef", "ast")):
            if ctx.supports_async is True and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason="AST inspection confirms both FunctionDef and AsyncFunctionDef handling with start and end lines.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            elif ctx.supports_async is False and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="contradicted",
                        reason="Type check only handles FunctionDef and omits AsyncFunctionDef.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="Parser implementation is unavailable or could not be verified from inspected files.",
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 2b. General async support (e.g., async HTTP client / async routes)
        if "async" in rtext:
            async_src = [
                s.id
                for s in ctx.sources
                if s.kind == "code"
                and (
                    (ctx.primary_symbol and s.symbol == ctx.primary_symbol.name and ctx.primary_symbol.is_async)
                    or re.search(r"\basync\s+def\b|\basync\s+function\b|\bawait\s+", "\n".join(s.lines))
                )
            ]
            if async_src:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason=f"Inspected code defines async behavior (e.g. '{ctx.primary_symbol.name if ctx.primary_symbol else 'source'}').",
                        sources=async_src[:1],
                        evidence_type="observation",
                    )
                )
            else:
                has_other_async = any(
                    sym.is_async
                    for fa in (*ctx.python_files.values(), *ctx.ts_files.values())
                    for sym in fa.symbols
                )
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason=(
                            "Async functions exist elsewhere in inspected files, though the selected entry symbol is synchronous."
                            if has_other_async
                            else "No async function definitions were observed in the inspected production files (entry appears synchronous)."
                        ),
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 2c. Configurable timeout check (only when timeout is the sole core requirement;
        # compound clauses like "timeout and raise on HTTP errors" go to AI evaluation)
        if "timeout" in rtext and not any(
            k in rtext for k in ("raise", "error", "exception", "retry", "backoff", "cancel", "status", "returning none")
        ):
            timeout_src = [
                s.id
                for s in ctx.sources
                if s.kind == "code" and re.search(r"\btimeout\b", "\n".join(s.lines), re.IGNORECASE)
            ]
            if timeout_src:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason="Cited source explicitly accepts or references a timeout parameter/configuration.",
                        sources=timeout_src[:1],
                        evidence_type="observation",
                    )
                )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="No timeout parameter was seen in the cited source lines.",
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 2d. Minimal / fewer / zero runtime dependencies
        if any(
            k in rtext
            for k in (
                "fewer required dependencies",
                "fewer dependencies",
                "minimal dependencies",
                "few dependencies",
                "zero runtime dependencies",
                "zero dependencies",
                "lightweight",
            )
        ):
            manifest_sources = [s.id for s in ctx.sources if s.kind == "manifest"]
            req_deps = [d for d in ctx.candidate.dependencies if d.kind == "required"]
            manifest_req = sorted(
                {
                    k
                    for m in ctx.manifests
                    if m.is_runtime and m.kind != "requirements"
                    for k in m.required_packages
                }
            )
            if not manifest_req:
                manifest_req = sorted(
                    {k for m in ctx.manifests if m.is_runtime for k in m.required_packages}
                )
            dep_preview = ", ".join(d.name for d in req_deps[:5]) or "none"
            man_preview = ", ".join(manifest_req[:5])
            man_note = (
                f" Runtime manifest declares {len(manifest_req)} ({man_preview}{'…' if len(manifest_req) > 5 else ''})."
                if manifest_req
                else ""
            )
            ev_sources = manifest_sources[:1] or code_sources[:1]
            if "zero" in rtext:
                is_zero = len(req_deps) == 0 and len(manifest_req) == 0
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported" if is_zero else "contradicted",
                        reason=f"Entry call path requires {len(req_deps)} third-party package(s) ({dep_preview}).{man_note}",
                        sources=ev_sources,
                        evidence_type="observation",
                    )
                )
            else:
                eff_count = max(len(req_deps), len(manifest_req)) if len(req_deps) == 0 and manifest_req else len(req_deps)
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported" if eff_count <= 2 else "unknown",
                        reason=f"Entry call path requires {len(req_deps)} third-party package(s) ({dep_preview}).{man_note}",
                        sources=ev_sources,
                        evidence_type="observation" if eff_count <= 2 else "unknown",
                    )
                )
            continue

        # 3. Decorators in range
        if "decorator" in rtext:
            if ctx.includes_decorators is True and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason="Start line calculation includes decorator_list minimum line.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            elif ctx.includes_decorators is False and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="contradicted",
                        reason="Definition start line uses node.lineno directly and omits decorators.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="Decorator handling is inside an unavailable helper or unverified path.",
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 4. GitHub permalink / commit pinning / path encoding
        if any(k in rtext for k in ("link", "permalink", "commit", "spaces")):
            src_text = "\n".join(line for s in ctx.sources if s.kind == "code" for line in s.lines)
            if "github.com" in src_text and "quote" in src_text and "#l" in src_text.lower() and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason="URL builder uses pinned commit, URL-encoded path via quote(), and line anchors.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="No verified permalink builder with commit pinning and path encoding found in candidate.",
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # 5. Standard library preference
        if "standard library" in rtext or "stdlib" in rtext:
            if ctx.uses_stdlib_only is True and code_sources:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="supported",
                        reason="All inspected imports belong to the Python standard library.",
                        sources=code_sources[:1],
                        evidence_type="observation",
                    )
                )
            elif ctx.uses_stdlib_only is False and (ctx.network_evidence_sources or code_sources):
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="contradicted",
                        reason="Inspected source imports third-party packages outside the standard library.",
                        sources=ctx.network_evidence_sources or code_sources[:1],
                        evidence_type="observation",
                    )
                )
            else:
                findings.append(
                    CandidateFinding(
                        requirement_id=req.id,
                        verdict="unknown",
                        reason="Dependency footprint could not be fully established from inspected files.",
                        sources=code_sources[:1],
                        evidence_type="unknown",
                    )
                )
            continue

        # Default: mark unknown unless LLM provides grounded cited verdict later
        findings.append(
            CandidateFinding(
                requirement_id=req.id,
                verdict="unknown",
                reason="Inspected files exist, but deterministic rules could not prove semantic fulfillment.",
                sources=code_sources[:1],
                evidence_type="unknown",
            )
        )

    return findings, discoveries


def simulate_interfaces(contexts: list[AnalyzedCandidateContext]) -> list[InterfaceConnection]:
    """Integration Simulator: compare outputs and inputs between extractors and linkers statically."""
    connections: list[InterfaceConnection] = []
    extractors = [c for c in contexts if c.scope == "extract" and c.emits_line_convention]
    linkers = [c for c in contexts if c.scope == "link" and c.expects_line_convention]

    for ext in extractors:
        # Skip candidates that already failed mandatory requirements with contradictions
        if ext.has_network_upload or ext.supports_async is False:
            continue
        ext_src = [s.id for s in ext.sources if s.kind == "code"][:1]
        for lnk in linkers:
            lnk_src = [s.id for s in lnk.sources if s.kind == "code"][:1]
            sources = [*ext_src, *lnk_src]
            if ext.emits_line_convention == "one_based_inclusive" and lnk.expects_line_convention == "zero_based_half_open":
                connections.append(
                    InterfaceConnection(
                        **{
                            "from": ext.candidate.id,
                            "to": lnk.candidate.id,
                            "state": "adapter",
                            "output": "One-based inclusive [first, last]",
                            "input": "Zero-based half-open [start, stop)",
                            "change": "Pass first - 1 and last. Supply repository, pinned SHA, and path from source record.",
                            "sources": sources,
                            "risks": ["Off-by-one error hides decorators if first is not decremented once."],
                        }
                    )
                )
            elif ext.emits_line_convention == lnk.expects_line_convention:
                connections.append(
                    InterfaceConnection(
                        **{
                            "from": ext.candidate.id,
                            "to": lnk.candidate.id,
                            "state": "direct",
                            "output": ext.emits_line_convention,
                            "input": lnk.expects_line_convention,
                            "change": "Direct interface compatibility; validate path and SHA before calling.",
                            "sources": sources,
                        }
                    )
                )
            else:
                connections.append(
                    InterfaceConnection(
                        **{
                            "from": ext.candidate.id,
                            "to": lnk.candidate.id,
                            "state": "unknown",
                            "output": ext.emits_line_convention or "unknown",
                            "input": lnk.expects_line_convention or "unknown",
                            "change": "Verify line-indexing convention before connecting.",
                            "sources": sources,
                        }
                    )
                )

    # Signature / async / exception compatibility checks across distinct complementary roles
    seen_pairs = {(c.from_, c.to) for c in connections}
    for producer in contexts:
        if producer.has_network_upload or not producer.primary_symbol:
            continue
        for consumer in contexts:
            if consumer.candidate.id == producer.candidate.id or consumer.has_network_upload or not consumer.primary_symbol:
                continue
            if producer.scope == consumer.scope:
                continue
            if (producer.candidate.id, consumer.candidate.id) in seen_pairs:
                continue
            p_sym = producer.primary_symbol
            c_sym = consumer.primary_symbol
            p_src = [s.id for s in producer.sources if s.kind == "code"][:1]
            c_src = [s.id for s in consumer.sources if s.kind == "code"][:1]
            risks: list[str] = []
            state: str = "direct"
            change = "Compatible signature boundary based on static inspection."
            if p_sym.is_async and not c_sym.is_async:
                state = "adapter"
                change = f"Producer '{p_sym.name}' is async while consumer '{c_sym.name}' is synchronous; await or adapt."
                risks.append("Synchronous caller cannot directly consume coroutine without await/event loop.")
            raised = getattr(p_sym, "exceptions_raised", [])
            caught = getattr(c_sym, "exceptions_caught", [])
            uncaught = [e for e in raised if e not in caught]
            if uncaught:
                risks.append(f"Producer may raise {', '.join(uncaught[:3])} not explicitly caught in consumer.")
            if state == "adapter" or risks:
                seen_pairs.add((producer.candidate.id, consumer.candidate.id))
                connections.append(
                    InterfaceConnection(
                        **{
                            "from": producer.candidate.id,
                            "to": consumer.candidate.id,
                            "state": state,
                            "output": getattr(p_sym, "return_annotation", None) or p_sym.signature,
                            "input": c_sym.signature,
                            "change": change,
                            "sources": [*p_src, *c_src],
                            "risks": risks,
                        }
                    )
                )
    return connections


def analyze_dependencies(ctx: AnalyzedCandidateContext) -> tuple[list[DependencyItem], DependencyRiskSummary]:
    """Dependency Risk Analyzer: inspect imports vs manifests, versions, stdlib, and license evidence."""
    items: list[DependencyItem] = []
    req_pkgs: dict[str, str] = {}
    opt_pkgs: dict[str, str] = {}
    pkg_manifest: dict[str, str] = {}
    license_found: str | None = ctx.candidate.license
    manifest_sources = [s.id for s in ctx.sources if s.kind == "manifest"]
    code_sources = [s.id for s in ctx.sources if s.kind == "code"]

    def _norm_pkg(name: str) -> str:
        return re.sub(r"[-_.]+", "-", name.strip().lower())

    has_pyproject_req = any(m.kind == "pyproject" and m.required_packages for m in ctx.manifests)

    for m in ctx.manifests:
        if m.license_name and not license_found:
            license_found = m.license_name
        # When pyproject.toml declares runtime deps, treat requirements.txt as dev/docs/tooling lockfile
        if m.kind == "requirements" and (has_pyproject_req or not m.is_runtime):
            for pkg, spec in {**m.required_packages, **m.optional_packages}.items():
                nk = _norm_pkg(pkg)
                if nk not in req_pkgs and nk not in opt_pkgs:
                    opt_pkgs[nk] = spec
                    pkg_manifest[nk] = m.path
            continue
        for pkg, spec in m.required_packages.items():
            nk = _norm_pkg(pkg)
            req_pkgs[nk] = spec
            pkg_manifest[nk] = m.path
        for pkg, spec in m.optional_packages.items():
            nk = _norm_pkg(pkg)
            if nk not in req_pkgs:
                opt_pkgs[nk] = spec
                pkg_manifest.setdefault(nk, m.path)

    seen_py_imports: set[str] = set()
    seen_ts_imports: set[str] = set()
    entry_chain_paths: set[str] = set()
    if ctx.candidate.entry and ctx.candidate.entry.path:
        entry_chain_paths.add(ctx.candidate.entry.path)
        if ctx.trace:
            entry_chain_paths.update(ctx.trace.helper_paths)
            entry_chain_paths.update(p for p, _ in ctx.trace.visited_nodes)

    scoped_py = (
        {p: fa for p, fa in ctx.python_files.items() if p in entry_chain_paths}
        if entry_chain_paths
        else {}
    )
    prod_py = {
        p: fa
        for p, fa in ctx.python_files.items()
        if not any(seg in p.lower() for seg in ("tests/", "test_", "docs/", "examples/"))
    }
    for fa in (scoped_py or prod_py or ctx.python_files).values():
        for imp in fa.imports:
            root_pkg = imp.split(".")[0]
            if root_pkg:
                seen_py_imports.add(root_pkg)

    scoped_ts = (
        {p: fa for p, fa in ctx.ts_files.items() if p in entry_chain_paths}
        if entry_chain_paths
        else {}
    )
    prod_ts = {
        p: fa
        for p, fa in ctx.ts_files.items()
        if not any(seg in p.lower() for seg in ("tests/", "__tests__", ".test.", ".spec.", "docs/", "examples/"))
    }
    for fa in (scoped_ts or prod_ts or ctx.ts_files).values():
        for imp in fa.imports:
            if imp.startswith("."):
                continue
            pkg_name = imp.removeprefix("node:")
            if pkg_name.startswith("@"):
                pkg_name = "/".join(pkg_name.split("/")[:2])
            else:
                pkg_name = pkg_name.split("/")[0]
            if pkg_name:
                seen_ts_imports.add(pkg_name)

    seen_imports = seen_py_imports | seen_ts_imports
    repo_short = ctx.candidate.repository.rsplit("/", 1)[-1].lower()
    non_stdlib = []
    seen_lower: set[str] = set()
    for pkg in sorted(seen_imports):
        low = pkg.lower()
        norm = _norm_pkg(pkg)
        seen_lower.add(norm)
        is_py_std = pkg in seen_py_imports and pkg in STDLIB_MODULES
        is_js_builtin = pkg in seen_ts_imports and low in _JS_TS_BUILTINS
        if is_py_std or is_js_builtin:
            items.append(DependencyItem(name=pkg, kind="stdlib"))
        elif norm in req_pkgs:
            items.append(
                DependencyItem(
                    name=pkg,
                    kind="required",
                    version_spec=req_pkgs[norm],
                    manifest=pkg_manifest.get(norm),
                )
            )
            non_stdlib.append(f"{pkg} ({req_pkgs[norm]})")
        elif norm in opt_pkgs:
            items.append(
                DependencyItem(
                    name=pkg,
                    kind="optional",
                    version_spec=opt_pkgs[norm],
                    manifest=pkg_manifest.get(norm),
                )
            )
        else:
            is_internal = (
                low == repo_short
                or any(
                    p.startswith(f"{pkg}/")
                    or p == f"{pkg}.py"
                    or p.startswith(f"src/{pkg}/")
                    or p == f"src/{pkg}.py"
                    or f"/{pkg}.py" in p
                    or f"/{pkg}/" in p
                    for p in ctx.python_files
                )
            )
            if not is_internal:
                items.append(
                    DependencyItem(
                        name=pkg,
                        kind="unknown",
                        note="Imported in code without a verified manifest version entry in inspected files.",
                    )
                )
                non_stdlib.append(f"{pkg} (version unknown)")

    repo_only_manifest_pkgs: list[str] = []
    for pkg_low, spec in sorted(req_pkgs.items()):
        if pkg_low not in seen_lower:
            if scoped_py or scoped_ts:
                repo_only_manifest_pkgs.append(f"{pkg_low} ({spec})")
                items.append(
                    DependencyItem(
                        name=pkg_low,
                        kind="optional",
                        version_spec=spec,
                        manifest=pkg_manifest.get(pkg_low),
                        note="Declared in repository manifest, not imported on the selected entry call path.",
                    )
                )
            else:
                items.append(
                    DependencyItem(
                        name=pkg_low,
                        kind="required",
                        version_spec=spec,
                        manifest=pkg_manifest.get(pkg_low),
                        note="Declared in inspected manifest.",
                    )
                )
                non_stdlib.append(f"{pkg_low} ({spec})")

    unknowns: list[str] = []
    if not license_found:
        unknowns.append("No LICENSE file or license metadata was confirmed in inspected files.")
    if not ctx.manifests and non_stdlib:
        unknowns.append("Third-party imports detected without an inspected dependency manifest.")

    maintenance_notes = [
        "Static revision snapshot only; runtime compatibility and security advisories not executed."
    ]
    if repo_only_manifest_pkgs:
        preview = ", ".join(repo_only_manifest_pkgs[:6])
        suffix = f" (+{len(repo_only_manifest_pkgs) - 6} more)" if len(repo_only_manifest_pkgs) > 6 else ""
        maintenance_notes.append(
            f"Repo manifest also declares packages outside the selected entry call path: {preview}{suffix}."
        )

    summary = DependencyRiskSummary(
        candidate_id=ctx.candidate.id,
        repository=ctx.candidate.repository,
        required_dependencies=non_stdlib,
        optional_dependencies=[f"{k} ({v})" for k, v in opt_pkgs.items()],
        stdlib_only=(len(non_stdlib) == 0) if seen_imports else None,
        license_evidence=license_found or "Unknown (no license evidence inspected)",
        conflicts=["Outbound network dependency violates local-only constraint."] if ctx.has_network_upload else [],
        unknowns=unknowns,
        maintenance_notes=maintenance_notes,
        sources=list(dict.fromkeys([*manifest_sources[:2], *code_sources[:2]])),
    )
    ctx.candidate.dependencies = items
    ctx.candidate.license = license_found
    return items, summary


def build_feature_gaps(
    requirements: list[Requirement],
    contexts: list[AnalyzedCandidateContext],
    interfaces: list[InterfaceConnection],
) -> list[FeatureGapItem]:
    """Feature Gap Analyzer: map every requirement to full, partial, missing, or unknown coverage."""
    gaps: list[FeatureGapItem] = []
    adapter_targets = {i.to for i in interfaces if i.state == "adapter"}

    for req in requirements:
        if req.priority != "required":
            continue
        applicable = [
            (ctx, f)
            for ctx in contexts
            for f in ctx.candidate.findings
            if f.requirement_id == req.id
        ]
        supported = [(ctx, f) for ctx, f in applicable if f.verdict == "supported" and not ctx.has_network_upload]
        unknowns = [(ctx, f) for ctx, f in applicable if f.verdict == "unknown"]

        if supported:
            best_ctx, best_f = supported[0]
            if best_ctx.candidate.id in adapter_targets:
                gaps.append(
                    FeatureGapItem(
                        requirement_id=req.id,
                        scope=req.scope,
                        status="partial",
                        summary=f"Candidate {best_ctx.candidate.id} supports behavior but needs an interface adapter.",
                        next_action="Add range adapter before calling permalink builder.",
                        sources=best_f.sources,
                    )
                )
            else:
                gaps.append(
                    FeatureGapItem(
                        requirement_id=req.id,
                        scope=req.scope,
                        status="full",
                        summary=f"Supported by candidate {best_ctx.candidate.id} under stated static assumptions.",
                        next_action="Verify license and integrate into target module.",
                        sources=best_f.sources,
                    )
                )
        elif req.scope == "view":
            gaps.append(
                FeatureGapItem(
                    requirement_id=req.id,
                    scope=req.scope,
                    status="missing",
                    summary="No inspected repository provides the required React citation view component.",
                    next_action="Build custom React citation component consuming validated permalink or source excerpt.",
                    sources=[],
                )
            )
        elif unknowns:
            u_ctx, u_f = unknowns[0]
            gaps.append(
                FeatureGapItem(
                    requirement_id=req.id,
                    scope=req.scope,
                    status="unknown",
                    summary=u_f.reason,
                    next_action=f"Inspect unavailable helpers or search for an alternative for {req.id}.",
                    sources=u_f.sources,
                )
            )
        else:
            gaps.append(
                FeatureGapItem(
                    requirement_id=req.id,
                    scope=req.scope,
                    status="missing",
                    summary="All inspected candidates failed this requirement.",
                    next_action=f"Search additional repositories or build a custom module for {req.id}.",
                    sources=[],
                )
            )
    return gaps


def build_performance_comparisons(contexts: list[AnalyzedCandidateContext]) -> list[PerformanceComparison]:
    """Performance Arena: compare theoretical time/space complexity without fabricating benchmarks."""
    rows: list[PerformanceComparison] = []
    for ctx in contexts:
        sym = ctx.primary_symbol
        src_ids = [s.id for s in ctx.sources if s.kind == "code"][:1]
        if sym is None or (ctx.trace and any("unavailable" in str(u.get("reason", "")).lower() for u in ctx.trace.unresolved_calls)):
            rows.append(
                PerformanceComparison(
                    scope=ctx.scope,
                    candidate_id=ctx.candidate.id,
                    symbol=ctx.candidate.entry.symbol if ctx.candidate.entry else None,
                    input_size="N = source file size / AST nodes",
                    time_complexity="Unknown (parser or callee implementation unavailable)",
                    space_complexity="Unknown",
                    output_size="Unknown",
                    bottlenecks=["Unresolved helper call prevents static complexity bound."],
                    assumptions=["Static inspection only; no runtime benchmarks performed."],
                    sources=src_ids,
                )
            )
        else:
            rows.append(
                PerformanceComparison(
                    scope=ctx.scope,
                    candidate_id=ctx.candidate.id,
                    symbol=sym.name,
                    input_size="N = source characters / AST nodes",
                    time_complexity=sym.estimated_time,
                    space_complexity=sym.estimated_space,
                    output_size=sym.output_size,
                    bottlenecks=[
                        "Single full-file AST parse per input."
                        if getattr(sym, "uses_ast_walk", False)
                        else "Bounded by local function operations."
                    ],
                    assumptions=["Theoretical static analysis only; no latency or RAM measurements."],
                    sources=src_ids,
                )
            )
    return rows


def build_reuse_and_architecture(
    request: JobRequest,
    requirements: list[Requirement],
    contexts: list[AnalyzedCandidateContext],
    interfaces: list[InterfaceConnection],
    gaps: list[FeatureGapItem],
) -> tuple[list[BuildVsReuseOption], list[ArchitectureNode], list[ProposedStep]]:
    """Generate Build vs Reuse comparisons, Architecture Mapping, and ordered implementation proposals."""
    bvr: list[BuildVsReuseOption] = []
    arch: list[ArchitectureNode] = []
    steps: list[ProposedStep] = []

    eligible_by_scope: dict[str, AnalyzedCandidateContext] = {}
    for ctx in contexts:
        has_conflict = any(f.verdict == "contradicted" for f in ctx.candidate.findings if any(r.id == f.requirement_id and r.priority == "required" for r in requirements))
        has_unknown_req = any(f.verdict == "unknown" for f in ctx.candidate.findings if any(r.id == f.requirement_id and r.priority == "required" for r in requirements))
        src_ids = [s.id for s in ctx.sources if s.kind == "code"][:2]

        if has_conflict:
            rec = "reject"
            changes = ["Do not adopt: violates mandatory requirement."]
        elif has_unknown_req:
            rec = "needs_evidence"
            changes = ["Resolve missing helper/parser files before deciding."]
        elif any(i.to == ctx.candidate.id and i.state == "adapter" for i in interfaces):
            rec = "adapt"
            changes = ["Add range adapter converting 1-based inclusive [first, last] to 0-based [first - 1, last)."]
            eligible_by_scope.setdefault(ctx.scope, ctx)
        else:
            rec = "reuse"
            changes = ["Preserve symbol, path, and inclusive line range; review license."]
            if ctx.scope not in eligible_by_scope or ctx.includes_decorators:
                eligible_by_scope[ctx.scope] = ctx

        lang_label = (ctx.candidate.language or "").strip()
        if lang_label:
            alt_text = f"Write a minimal custom {ctx.scope} module directly in {lang_label}."
        elif ctx.is_ts_js:
            alt_text = f"Write a minimal custom {ctx.scope} module directly in TypeScript/JavaScript."
        else:
            alt_text = f"Write a minimal custom {ctx.scope} module using standard library primitives directly."

        bvr.append(
            BuildVsReuseOption(
                scope=ctx.scope,
                candidate_id=ctx.candidate.id,
                recommendation=rec,
                reuse_changes=changes,
                custom_alternative=alt_text,
                dependencies=[d.name for d in ctx.candidate.dependencies if d.kind != "stdlib"],
                maintenance_notes=["Static evaluation; confirm license compatibility before merging."],
                sources=src_ids,
            )
        )

    order = 1
    backend_mod = next((m for m in request.project.modules if "backend" in m.lower()), "1_backend/").rstrip("/")
    frontend_mod = next((m for m in request.project.modules if "frontend" in m.lower()), "2_frontend/").rstrip("/")

    if "extract" in eligible_by_scope:
        ext = eligible_by_scope["extract"]
        target = f"{backend_mod}/analysis/spans.py"
        ext_srcs = [s.id for s in ext.sources if s.kind == "code"][:1]
        arch.append(
            ArchitectureNode(
                scope="extract",
                role_label="Function Span Extractor",
                origin="suggested_by_evaloryx",
                target_path=target,
                path_status="proposed_file",
                selected_candidate_id=ext.candidate.id,
                action="reuse",
                inputs=["Python source text"],
                consumers=[f"{backend_mod}/citations.py"],
                boundary_changes=["Emit 1-based inclusive [first, last] ranges."],
                sources=ext_srcs,
            )
        )
        steps.append(
            ProposedStep(
                order=order,
                target=target,
                path_status="proposed_file",
                action="reuse",
                requirements=[r.id for r in requirements if r.scope in {"extract", "all"} and r.priority == "required"],
                sources=ext_srcs,
                detail=f"Reuse {ext.candidate.entry.symbol if ext.candidate.entry else 'extractor'} from {ext.candidate.repository} after license review.",
            )
        )
        order += 1

    if "link" in eligible_by_scope:
        lnk = eligible_by_scope["link"]
        target = f"{backend_mod}/citations.py"
        lnk_srcs = [s.id for s in lnk.sources if s.kind == "code"][:1]
        has_adapter = any(i.to == lnk.candidate.id and i.state == "adapter" for i in interfaces)
        action = "adapt" if has_adapter else "reuse"
        arch.append(
            ArchitectureNode(
                scope="link",
                role_label="Citation Link Builder",
                origin="suggested_by_evaloryx",
                target_path=target,
                path_status="proposed_file",
                selected_candidate_id=lnk.candidate.id,
                action=action,
                inputs=["Repository, pinned SHA, path, 1-based inclusive [first, last]"],
                consumers=[f"{frontend_mod}/SourceCitation.tsx"],
                boundary_changes=["Convert start once (first - 1, last) before calling zero-based permalink builder." if has_adapter else "Validate inputs before formatting."],
                sources=lnk_srcs,
            )
        )
        steps.append(
            ProposedStep(
                order=order,
                target=target,
                path_status="proposed_file",
                action=action,
                requirements=[r.id for r in requirements if r.scope in {"link", "all"} and r.priority == "required"],
                sources=lnk_srcs,
                detail="Validate pinned commit, path, and range; adapt [first, last] to [first - 1, last) if using zero-based builder.",
            )
        )
        order += 1

    for gap in gaps:
        if gap.status == "missing" and gap.scope == "view":
            target = f"{frontend_mod}/SourceCitation.tsx"
            arch.append(
                ArchitectureNode(
                    scope="view",
                    role_label="Citation Results View",
                    origin="suggested_by_evaloryx",
                    target_path=target,
                    path_status="proposed_file",
                    selected_candidate_id=None,
                    action="build",
                    inputs=["Validated permalink (nullable) and source excerpt lines"],
                    consumers=["Search results UI"],
                    boundary_changes=["Render clickable permalink for real sources; show excerpt fallback when link is null."],
                    sources=[],
                )
            )
            steps.append(
                ProposedStep(
                    order=order,
                    target=target,
                    path_status="proposed_file",
                    action="build",
                    requirements=[gap.requirement_id],
                    sources=[],
                    detail="Build React SourceCitation component showing clickable pinned GitHub links or bounded source excerpts.",
                )
            )
            order += 1

    return bvr, arch, steps
