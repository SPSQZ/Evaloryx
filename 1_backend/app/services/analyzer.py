from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.analysis.call_graph import trace_python_calls
from app.analysis.manifest import ManifestInfo, parse_manifest
from app.analysis.python_ast import PythonAnalyzer, PythonFileAnalysis, Symbol
from app.analysis.treesitter_analyzer import MultiLangSymbol, TSFileAnalysis, TreeSitterAnalyzer
from app.analysis.ts_call_graph import _JS_TS_BUILTINS, trace_ts_calls
from app.analysis.universal_slicer import (
    detect_language_from_path,
    is_manifest_path,
    is_universal_code_path,
    slice_relevant_windows,
)
from app.core.config import settings
from app.core.models import (
    Candidate,
    CandidateEntry,
    CostMetrics,
    CoverageEvidence,
    Discovery,
    EvidenceReport,
    JobRequest,
    Requirement,
    SourceKind,
    SourceRecord,
)
from app.core.security import redact_secrets
from app.core.storage import StorageBackend, hash_assumptions, hash_content
from app.services.evidence import EvidenceValidator
from app.services.features import (
    AnalyzedCandidateContext,
    analyze_dependencies,
    build_feature_gaps,
    build_performance_comparisons,
    build_reuse_and_architecture,
    evaluate_candidate_findings,
    simulate_interfaces,
)
from app.services.github import GitHubClient, GitHubCodeSearchUnavailable
from app.services.llm import ConfigurableLLMClient
from app.services.requirements import (
    build_requirements,
    build_requirements_and_queries,
    generate_search_queries,
)
from app.services.scout import build_gap_followup_queries, build_scout_queries

ProgressCallback = Callable[[str, str, str, str | None], Awaitable[None]]

CODE_EXTS = (".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".go")
DOC_NAMES = {
    "readme.md",
    "readme",
    "pyproject.toml",
    "requirements.txt",
    "package.json",
    "go.mod",
    "cargo.toml",
    "license",
    "license.md",
}


@dataclass
class RepositorySnapshot:
    """In-memory snapshot of a single repository at a pinned revision (used for testing & fixtures)."""

    candidate_id: str
    repository: str
    commit: str
    files: dict[str, str]
    scope: str = "all"
    illustrative: bool = False


def _file_kind(path: str) -> SourceKind:
    name = path.lower().rsplit("/", 1)[-1]
    if name.startswith("readme"):
        return "doc"
    if name in DOC_NAMES or is_manifest_path(path):
        return "manifest"
    return "code"


def _score_tree_path(path: str, terms: list[str], repo_name: str = "") -> tuple[int, str]:
    lower = path.lower()
    name = lower.rsplit("/", 1)[-1]
    score = 0
    if name in DOC_NAMES:
        score += 55
    if lower.startswith("src/") or (repo_name and lower.startswith(f"{repo_name.lower()}/")):
        score += 22
    if any(t in lower for t in terms):
        score += 25
    if lower.endswith(".py"):
        score += 15
    elif any(lower.endswith(ext) for ext in CODE_EXTS):
        score += 10
    if any(
        seg in lower
        for seg in (
            "tests/",
            "/tests/",
            "test/",
            "/test/",
            "__tests__/",
            "test_",
            ".test.",
            ".spec.",
            "docs/",
            "/docs/",
            "examples/",
            "scripts/",
            "benchmarks/",
        )
    ):
        score -= 55
    return -score, path


_SHARED_PY = PythonAnalyzer()
_SHARED_TS = TreeSitterAnalyzer()


class RepositoryAnalyzer:
    """Coordinates read-only GitHub discovery, code intelligence, 7 feature analyzers, and evidence validation."""

    def __init__(
        self,
        github: GitHubClient | None = None,
        llm: ConfigurableLLMClient | None = None,
        storage: StorageBackend | None = None,
    ) -> None:
        self.github = github or GitHubClient()
        self.llm = llm or ConfigurableLLMClient()
        self.storage = storage
        self.py = _SHARED_PY
        self.ts = _SHARED_TS

    def _parse_explicit_repos(self, request: JobRequest) -> tuple[list[str], list[str], bool]:
        import re

        values = [v.strip() for v in request.repositories if v.strip()]
        for slot in request.slots:
            if slot.repository and slot.repository.strip():
                values.append(slot.repository.strip())
        explicit_supplied = len(values) > 0
        values += re.findall(r"https?://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", request.query)

        valid: list[str] = []
        rejected: list[str] = []
        for raw in values:
            norm = self.github.normalize_repo(raw)
            if norm:
                if norm not in valid:
                    valid.append(norm)
            else:
                if raw not in rejected:
                    rejected.append(raw)
        return valid, rejected, explicit_supplied

    def _explicit_repos(self, request: JobRequest) -> list[str]:
        valid, _, _ = self._parse_explicit_repos(request)
        return valid

    async def run(self, request: JobRequest, progress: ProgressCallback) -> EvidenceReport:
        try:
            return await self._run_impl(request, progress)
        finally:
            await self.github.aclose()

    async def _run_impl(self, request: JobRequest, progress: ProgressCallback) -> EvidenceReport:
        t0 = time.monotonic()
        await progress("active", "discover", "Interpreting requirements and preparing GitHub discovery", "all")
        requirements, search_queries = await build_requirements_and_queries(request, self.llm)
        max_repos = min(request.max_repositories or settings.max_repositories, settings.max_repositories)
        repos, rejected_repos, explicit_supplied = self._parse_explicit_repos(request)
        limitations: list[str] = [
            f"Rejected invalid or disallowed repository identifier: {redact_secrets(r)}."
            for r in rejected_repos
        ]
        search_requests_used = 0

        if not repos and explicit_supplied:
            return self._empty_report(
                request,
                requirements,
                search_queries,
                "All supplied repository URLs or identifiers were invalid or blocked by security rules.",
                limitations,
                t0,
            )

        used_search_queries: list[str] = list(search_queries)
        if not repos:
            scout_qs = build_scout_queries(request, requirements, max_queries=3)
            repo_qs = [sq for sq in scout_qs if sq.kind in {"domain_repo", "relaxed_fallback"}]
            if not repo_qs:
                repo_qs = []
            for sq in repo_qs:
                if sq.kind == "relaxed_fallback" and repos:
                    continue
                if search_requests_used >= settings.max_search_requests_per_job:
                    break
                try:
                    search_requests_used += 1
                    used_search_queries.append(sq.query)
                    await progress(
                        "active",
                        "discover",
                        f"Searching GitHub repositories with context-scoped query: {sq.query}",
                        sq.scope,
                    )
                    found = await self.github.search_repositories(sq.query, max_repos)
                    for r in found:
                        fn = r.get("full_name")
                        if fn and fn not in repos:
                            repos.append(fn)
                except Exception as exc:
                    limitations.append(f"Repository search failed: {redact_secrets(type(exc).__name__)}.")

        repos = repos[:max_repos]
        if not repos:
            return self._empty_report(
                request,
                requirements,
                used_search_queries,
                "No repositories were discovered. Supply GitHub repository URLs or configure a GitHub token.",
                limitations,
                t0,
            )

        snapshots: list[RepositorySnapshot] = []
        cache_hits = 0

        async def _fetch_repo_snapshot(cid: str, full_name: str, role_scope: str = "all") -> RepositorySnapshot | None:
            nonlocal search_requests_used
            await progress("active", "discover", f"Resolving pinned revision for {full_name}", role_scope)
            try:
                meta = await self.github.repository(full_name)
                default_branch = meta.get("default_branch", "main")
                sha = await self.github.resolve_commit(full_name, default_branch)
                tree = await self.github.tree(full_name, sha)
                if tree.get("truncated"):
                    limitations.append(f"{full_name}: Git tree was truncated by GitHub.")

                repo_short = full_name.rsplit("/", 1)[-1]
                all_blobs = [
                    x["path"]
                    for x in tree.get("tree", [])[:20000]
                    if x.get("type") == "blob"
                ]

                terms = [
                    tok.lower()
                    for q in used_search_queries
                    for tok in q.split()
                    if len(tok) >= 3 and not tok.lower().startswith("language:")
                ]

                code_search_paths: list[str] = []
                if self.github.token:
                    for q in used_search_queries[:2]:
                        if search_requests_used >= settings.max_search_requests_per_job:
                            break
                        try:
                            search_requests_used += 1
                            hits = await self.github.search_code(q, repo=full_name, limit=6)
                            for h in hits:
                                if h.get("path") and h["path"] not in code_search_paths:
                                    code_search_paths.append(h["path"])
                        except GitHubCodeSearchUnavailable:
                            limitations.append(
                                f"{full_name}: GitHub Code Search unavailable; fell back to tree-ranked file inspection."
                            )
                            break
                        except Exception:
                            break
                else:
                    limitations.append(
                        f"{full_name}: GitHub Code Search skipped (no GITHUB_TOKEN); used tree-ranked file inspection."
                    )

                candidate_paths = [
                    p
                    for p in all_blobs
                    if is_manifest_path(p) or is_universal_code_path(p)
                ]
                if not any(is_universal_code_path(p) for p in candidate_paths):
                    limitations.append(
                        f"{full_name}: no recognizable source code files were found in repository tree."
                    )
                candidate_paths.sort(key=lambda p: _score_tree_path(p, terms, repo_short))

                # Layer-2 AI file-picker fin (paths only, ultra-low token cost, validated against tree)
                ai_picked_paths: list[str] = []
                if self.llm.status(local_only=request.local_only).available and candidate_paths:
                    non_doc_tree = [
                        p
                        for p in candidate_paths
                        if not any(seg in p.lower() for seg in ("tests/", "/tests/", "docs/", "/docs/", "node_modules/", "dist/", "build/"))
                    ] or candidate_paths
                    readme_excerpt = ""
                    readme_path = next((p for p in candidate_paths if p.lower().rsplit("/", 1)[-1].startswith("readme")), None)
                    if readme_path:
                        try:
                            rf = await self.github.fetch_file(full_name, readme_path, sha, prefer_raw=not bool(meta.get("private")))
                            if not rf.is_binary:
                                readme_excerpt = rf.content[:600]
                        except Exception:
                            pass
                    picked = await self.llm.select_key_files(
                        query=request.query,
                        required=[r.text for r in requirements if r.priority == "required"],
                        tree_paths=non_doc_tree[:260],
                        readme_excerpt=readme_excerpt,
                        code_terms=terms[:10],
                        max_pick=12,
                        local_only=request.local_only,
                    )
                    if picked:
                        ai_picked_paths = picked.paths
                        for ct in picked.code_terms:
                            if ct not in used_search_queries:
                                used_search_queries.append(ct)

                ordered_paths = list(dict.fromkeys([*ai_picked_paths, *code_search_paths, *candidate_paths]))
                selected = ordered_paths[: settings.max_files_per_repository]

                await progress("active", "inspect", f"Fetching {len(selected)} pinned files from {full_name}@{sha[:7]}", role_scope)
                files_map: dict[str, str] = {}

                is_private = bool(meta.get("private"))

                async def _fetch_one(path: str) -> None:
                    try:
                        fetched = await self.github.fetch_file(full_name, path, sha, prefer_raw=not is_private)
                        if fetched.is_binary:
                            limitations.append(f"{full_name}:{path} is binary and was skipped.")
                            return
                        files_map[path] = fetched.content
                    except Exception as exc:
                        limitations.append(
                            f"{full_name}:{path} could not be read ({redact_secrets(type(exc).__name__)})."
                        )

                await asyncio.gather(*(_fetch_one(p) for p in selected))
                if files_map:
                    return RepositorySnapshot(
                        candidate_id=cid,
                        repository=full_name,
                        commit=sha,
                        files=files_map,
                        scope=role_scope,
                        illustrative=False,
                    )
            except Exception as exc:
                limitations.append(
                    f"{full_name}: repository inspection failed ({redact_secrets(type(exc).__name__)}: {redact_secrets(str(exc)[:140])})."
                )
            return None

        for idx, full_name in enumerate(repos, 1):
            snap = await _fetch_repo_snapshot(f"C{idx}", full_name, "all")
            if snap is not None:
                snapshots.append(snap)

        if not snapshots:
            return self._empty_report(
                request,
                requirements,
                used_search_queries,
                "All discovered repositories failed inspection.",
                limitations,
                t0,
            )

        stop_reason = "Bounded read-only inspection completed; no candidate code was cloned or executed."
        report, cache_hits = await self.analyze_snapshots(
            request=request,
            requirements=requirements,
            snapshots=snapshots,
            search_queries=used_search_queries,
            limitations=limitations,
            progress=progress,
            github_requests=self.github.request_count,
            started_monotonic=t0,
            stop_reason=stop_reason,
        )

        # Real Adaptive Search pass: if required gaps remain and budget allows, search GitHub for complementary repos.
        req_by_id = {r.id: r for r in requirements}
        unresolved_gap_texts = [
            req_by_id[g.requirement_id].text
            for g in report.feature_gaps
            if g.status in {"missing", "unknown"}
            and g.requirement_id in req_by_id
            and req_by_id[g.requirement_id].priority == "required"
        ]
        if (
            unresolved_gap_texts
            and len(snapshots) < max_repos
            and search_requests_used < settings.max_search_requests_per_job
        ):
            followup_qs = build_gap_followup_queries(
                request,
                unresolved_gap_texts,
                exclude_queries=set(used_search_queries),
            )
            already_repos = {s.repository.lower() for s in snapshots}
            new_snaps: list[RepositorySnapshot] = []
            for fq in followup_qs:
                if len(snapshots) + len(new_snaps) >= max_repos:
                    break
                if search_requests_used >= settings.max_search_requests_per_job:
                    break
                await progress(
                    "active",
                    "discover",
                    f"Adaptive Search querying GitHub for unresolved gap: {fq.query}",
                    fq.scope,
                )
                used_search_queries.append(fq.query)
                search_requests_used += 1
                try:
                    hits = await self.github.search_repositories(fq.query, 3)
                except Exception as exc:
                    limitations.append(
                        f"Adaptive Search failed for '{fq.query}': {redact_secrets(type(exc).__name__)}."
                    )
                    continue
                for hit in hits:
                    fn = hit.get("full_name")
                    if not fn or fn.lower() in already_repos:
                        continue
                    already_repos.add(fn.lower())
                    next_cid = f"C{len(snapshots) + len(new_snaps) + 1}"
                    extra_snap = await _fetch_repo_snapshot(next_cid, fn, fq.scope)
                    if extra_snap is not None:
                        new_snaps.append(extra_snap)
                        if len(snapshots) + len(new_snaps) >= max_repos:
                            break

            if new_snaps:
                snapshots.extend(new_snaps)
                await progress(
                    "active",
                    "analyze",
                    f"Re-analyzing {len(snapshots)} candidates after Adaptive Search added {len(new_snaps)} repo(s)",
                    "all",
                )
                stop_reason = (
                    f"Bounded read-only inspection + Adaptive Search pass completed "
                    f"(added {len(new_snaps)} complementary candidate(s))."
                )
                report, extra_hits = await self.analyze_snapshots(
                    request=request,
                    requirements=requirements,
                    snapshots=snapshots,
                    search_queries=used_search_queries,
                    limitations=limitations,
                    progress=progress,
                    github_requests=self.github.request_count,
                    started_monotonic=t0,
                    stop_reason=stop_reason,
                )
                cache_hits += extra_hits
            elif followup_qs:
                report.coverage.search_queries = list(dict.fromkeys(used_search_queries))
                report.coverage.stop_reason = (
                    f"{stop_reason} Adaptive Search ran {len(followup_qs)} gap query(ies) with no new candidates."
                )

        if report.metrics:
            report.metrics.cache_hits = cache_hits
            report.metrics.github_requests = self.github.request_count
        return report

    async def analyze_snapshots(
        self,
        *,
        request: JobRequest,
        requirements: list[Requirement],
        snapshots: list[RepositorySnapshot],
        search_queries: list[str] | None = None,
        limitations: list[str] | None = None,
        progress: ProgressCallback | None = None,
        github_requests: int = 0,
        started_monotonic: float | None = None,
        stop_reason: str = "Bounded static inspection completed.",
        illustrative: bool = False,
    ) -> tuple[EvidenceReport, int]:
        """Run code intelligence, Knowledge Index lookup, 7 analyzers, and EvidenceValidator on snapshots."""
        t0 = started_monotonic or time.monotonic()
        all_limitations = list(limitations or [])
        all_sources: list[SourceRecord] = []
        all_discoveries: list[Discovery] = []
        contexts: list[AnalyzedCandidateContext] = []
        inspected_ids: list[str] = []
        inspected_paths: list[str] = []
        unresolved: list[str] = []
        cache_hits = 0

        assumptions_sig = hash_assumptions(
            {
                "query": request.query,
                "req": [r.model_dump() for r in requirements],
                "local_only": request.local_only,
            }
        )

        query_terms = [
            tok.lower()
            for tok in [*(search_queries or []), request.query]
            for tok in tok.split()
            if len(tok) >= 3
        ]

        target_paths = [
            s.target_path.strip().lstrip("/").replace("\\", "/")
            for s in request.slots
            if s.target_path and s.target_path.strip() and s.target_path.strip().upper() != "TBD"
        ]
        all_dep_risks = []

        for snap in snapshots:
            if progress:
                await progress("active", "inspect", f"Parsing AST & tracing calls for {snap.repository}", snap.scope)

            py_analyses: dict[str, PythonFileAnalysis] = {}
            ts_analyses: dict[str, TSFileAnalysis] = {}
            manifests: list[ManifestInfo] = []
            cand_sources: list[SourceRecord] = []
            readme_parts: list[str] = []
            all_symbols: list[tuple[str, Symbol | MultiLangSymbol]] = []
            language_detected: str | None = None

            for path, content in snap.files.items():
                inspected_paths.append(f"{snap.repository}:{path}")
                kind = _file_kind(path)
                if kind == "doc":
                    readme_parts.append(content)
                elif kind == "manifest":
                    manifests.append(parse_manifest(path, content))

                if path.endswith(".py"):
                    language_detected = "Python"
                    fa = self.py.analyze_file(path, content)
                    if fa.parse_error:
                        all_limitations.append(f"{snap.repository}:{path} Python parse error ({fa.parse_error}).")
                    py_analyses[path] = fa
                    for sym in fa.symbols:
                        all_symbols.append((path, sym))
                elif any(path.endswith(ext) for ext in (".ts", ".tsx", ".mts", ".js", ".jsx", ".mjs", ".java", ".go")):
                    ts_fa = self.ts.analyze_file(path, content)
                    if ts_fa.parse_error:
                        all_limitations.append(f"{snap.repository}:{path}: {ts_fa.parse_error}.")
                    elif ts_fa.symbols or ts_fa.imports:
                        language_detected = language_detected or ts_fa.language
                        ts_analyses[path] = ts_fa
                        for sym in ts_fa.symbols:
                            all_symbols.append((path, sym))
                elif kind == "code":
                    language_detected = language_detected or detect_language_from_path(path)

            # Persist inspected files into the offline SQLite FTS5 index for word-by-word search
            if self.storage is not None and not snap.illustrative and not illustrative:
                syms_by_path: dict[str, list[str]] = {}
                for spath, sym_obj in all_symbols:
                    syms_by_path.setdefault(spath, []).append(sym_obj.name)
                for path, content in snap.files.items():
                    self.storage.index_file(
                        snap.repository,
                        snap.commit,
                        path,
                        syms_by_path.get(path, []),
                        content,
                    )

            # Select best primary symbol & infer role scope if set to 'all'
            entry_path, primary_sym, inferred_scope = self._pick_entry_symbol(
                snap, all_symbols, query_terms, target_paths=target_paths
            )
            scope = snap.scope if snap.scope != "all" else inferred_scope
            is_ts_entry = bool(entry_path and entry_path in ts_analyses)

            # Build validated SourceRecords for doc, entry symbol, and called helpers
            doc_paths = [p for p in snap.files if _file_kind(p) == "doc"]
            manifest_paths = [p for p in snap.files if _file_kind(p) == "manifest"]

            for dp in doc_paths[:1]:
                sid = f"{snap.candidate_id}-DOC1"
                rec = EvidenceValidator.build_source_record(
                    source_id=sid,
                    candidate_id=snap.candidate_id,
                    repository=snap.repository,
                    commit=snap.commit,
                    path=dp,
                    content=snap.files[dp],
                    start_line=1,
                    end_line=min(40, len(snap.files[dp].splitlines()) or 1),
                    symbol=None,
                    kind="doc",
                    illustrative=snap.illustrative or illustrative,
                )
                if rec:
                    cand_sources.append(rec)

            for idx_m, mp in enumerate(manifest_paths[:2], 1):
                sid = f"{snap.candidate_id}-MAN{idx_m}"
                rec = EvidenceValidator.build_source_record(
                    source_id=sid,
                    candidate_id=snap.candidate_id,
                    repository=snap.repository,
                    commit=snap.commit,
                    path=mp,
                    content=snap.files[mp],
                    start_line=1,
                    end_line=min(40, len(snap.files[mp].splitlines()) or 1),
                    symbol=None,
                    kind="manifest",
                    illustrative=snap.illustrative or illustrative,
                )
                if rec:
                    cand_sources.append(rec)

            trace = None
            cached_payload: dict | None = None
            network_sources: list[str] = []
            if entry_path and primary_sym:
                # Knowledge Index check / invalidation + real payload reuse when revision & content match
                if self.storage is not None and not snap.illustrative:
                    content_hash = hash_content(snap.files[entry_path])
                    self.storage.invalidate_path(snap.repository, entry_path, content_hash)
                    cached = self.storage.get_knowledge(
                        snap.repository,
                        snap.commit,
                        entry_path,
                        primary_sym.name,
                        settings.analysis_version,
                        assumptions_sig,
                    )
                    if cached is not None and cached.get("content_hash") == content_hash:
                        cache_hits += 1
                        cached_payload = cached.get("payload")

                entry_sid = f"{snap.candidate_id}-S1"
                entry_rec = EvidenceValidator.build_source_record(
                    source_id=entry_sid,
                    candidate_id=snap.candidate_id,
                    repository=snap.repository,
                    commit=snap.commit,
                    path=entry_path,
                    content=snap.files[entry_path],
                    start_line=primary_sym.start_line,
                    end_line=primary_sym.end_line,
                    symbol=primary_sym.name,
                    kind="code",
                    illustrative=snap.illustrative or illustrative,
                )
                if entry_rec:
                    cand_sources.append(entry_rec)
                    if primary_sym.network_sinks:
                        network_sources.append(entry_sid)

                if is_ts_entry:
                    trace = trace_ts_calls(
                        ts_analyses, entry_path, primary_sym.name, max_depth=settings.max_call_depth
                    )
                else:
                    trace = trace_python_calls(
                        py_analyses, entry_path, primary_sym.name, max_depth=settings.max_call_depth
                    )
                for u in trace.unresolved_calls:
                    if "unavailable" in str(u.get("reason", "")).lower():
                        unresolved.append(
                            f"{snap.candidate_id} ({snap.repository}): {u['caller_path']}:{u['call']} — {u['reason']}."
                        )

                # Cite helper files visited by call graph (Python or TS/JS)
                helper_counter = 2
                for h_path, h_sym in trace.visited_nodes:
                    if h_path == entry_path and h_sym == primary_sym.name:
                        continue
                    h_fa = ts_analyses.get(h_path) if is_ts_entry else py_analyses.get(h_path)
                    h_sym_obj = next((s for s in h_fa.symbols if s.name == h_sym), None) if h_fa else None
                    if h_sym_obj and h_path in snap.files:
                        h_sid = f"{snap.candidate_id}-S{helper_counter}"
                        helper_counter += 1
                        h_rec = EvidenceValidator.build_source_record(
                            source_id=h_sid,
                            candidate_id=snap.candidate_id,
                            repository=snap.repository,
                            commit=snap.commit,
                            path=h_path,
                            content=snap.files[h_path],
                            start_line=h_sym_obj.start_line,
                            end_line=h_sym_obj.end_line,
                            symbol=h_sym_obj.name,
                            kind="code",
                            illustrative=snap.illustrative or illustrative,
                        )
                        if h_rec:
                            cand_sources.append(h_rec)
                            if h_sym_obj.network_sinks:
                                network_sources.extend([entry_sid, h_sid])

                # Persist in Knowledge Index with helper dependencies
                if self.storage is not None and not snap.illustrative:
                    deps = [(snap.repository, hp) for hp in trace.helper_paths]
                    self.storage.put_knowledge(
                        snap.repository,
                        snap.commit,
                        entry_path,
                        primary_sym.name,
                        settings.analysis_version,
                        assumptions_sig,
                        hash_content(snap.files[entry_path]),
                        {
                            "scope": scope,
                            "complexity": primary_sym.estimated_time,
                            "network_sinks": [s["sink"] for s in trace.transitive_network_sinks],
                        },
                        deps,
                    )
            else:
                # Universal any-language fallback: zero-token relevant line-window slicing with real pinned permalinks
                code_paths = [p for p in snap.files if _file_kind(p) == "code"]
                code_paths.sort(key=lambda p: _score_tree_path(p, query_terms, snap.repository.rsplit("/", 1)[-1]))
                s_idx = 1
                for cp in code_paths[:3]:
                    windows = slice_relevant_windows(snap.files[cp], query_terms, max_windows=2)
                    for w in windows:
                        rec = EvidenceValidator.build_source_record(
                            source_id=f"{snap.candidate_id}-S{s_idx}",
                            candidate_id=snap.candidate_id,
                            repository=snap.repository,
                            commit=snap.commit,
                            path=cp,
                            content=snap.files[cp],
                            start_line=w.start_line,
                            end_line=w.end_line,
                            symbol=w.symbol_hint,
                            kind="code",
                            illustrative=snap.illustrative or illustrative,
                        )
                        if rec:
                            cand_sources.append(rec)
                            s_idx += 1
                            if s_idx > 5:
                                break
                    if s_idx > 5:
                        break
                if code_paths and not entry_path:
                    entry_path = code_paths[0]

            # Infer concrete behavioral attributes from inspected AST / Tree-sitter
            if is_ts_entry:
                supports_async, includes_decorators, emits_conv, expects_conv, uses_stdlib = self._infer_ts_capabilities(
                    snap, ts_analyses, primary_sym, trace
                )
            else:
                supports_async, includes_decorators, emits_conv, expects_conv, uses_stdlib = self._infer_capabilities(
                    snap, py_analyses, primary_sym, trace
                )
            has_network_upload = bool(trace and trace.transitive_network_sinks) or bool(
                primary_sym and primary_sym.network_sinks
            )

            entry = CandidateEntry(path=entry_path, symbol=primary_sym.name) if entry_path and primary_sym else (
                CandidateEntry(path=entry_path, symbol=None) if entry_path else None
            )
            analysis_mode = "ast" if primary_sym is not None else ("text_inspection" if entry_path else None)
            complexity = (
                f"{primary_sym.estimated_time} {primary_sym.estimated_space}"
                if primary_sym
                else "Line-window inspection only (no AST grammar for this language)." if entry_path else "Unknown from inspected source."
            )
            caveats = ["Static inspection only; candidate code was not executed."]
            if analysis_mode == "text_inspection":
                caveats.append(
                    f"Analyzed via targeted line-window inspection ({language_detected or 'source text'}); no AST call graph built."
                )
            if cached_payload:
                if isinstance(cached_payload.get("scope"), str) and cached_payload["scope"]:
                    scope = cached_payload["scope"]
                if isinstance(cached_payload.get("complexity"), str) and cached_payload["complexity"]:
                    complexity = f"{cached_payload['complexity']} (reused from Knowledge Index)"
                caveats.append("Reused cached analysis metadata from Knowledge Index (source lines re-validated).")

            cand = Candidate(
                id=snap.candidate_id,
                scope=scope,
                repository=snap.repository,
                commit=snap.commit,
                entry=entry,
                findings=[],
                complexity=complexity,
                caveats=caveats,
                language=language_detected,
                analysis_mode=analysis_mode,  # type: ignore[arg-type]
            )

            ctx = AnalyzedCandidateContext(
                candidate=cand,
                python_files=py_analyses,
                ts_files=ts_analyses,
                is_ts_js=is_ts_entry,
                manifests=manifests,
                sources=cand_sources,
                primary_symbol=primary_sym,
                trace=trace,
                readme_text="\n".join(readme_parts),
                scope=scope,
                emits_line_convention=emits_conv,
                expects_line_convention=expects_conv,
                supports_async=supports_async,
                includes_decorators=includes_decorators,
                uses_stdlib_only=uses_stdlib,
                has_network_upload=has_network_upload,
                network_evidence_sources=list(dict.fromkeys(network_sources)),
            )

            _, dep_risk = analyze_dependencies(ctx)
            all_dep_risks.append(dep_risk)
            findings, discoveries = evaluate_candidate_findings(ctx, requirements)

            # Optional LLM enrichment when not local_only: resolve unknowns and enrich non-contradicted reasons
            if self.llm.status(local_only=request.local_only).available and cand_sources:
                if progress:
                    await progress("active", "analyze", f"Running grounded AI analysis for {snap.repository}", scope)
                call_chain = [f"{p}:{s}" for p, s in trace.visited_nodes] if trace else []
                dep_names = [f"{d.name} ({d.kind})" for d in cand.dependencies]
                llm_eval = await self.llm.evaluate_candidate(
                    query=request.query,
                    requirements=[r.model_dump() for r in requirements],
                    candidate_id=cand.id,
                    repository=cand.repository,
                    sources=[s.model_dump() for s in cand_sources],
                    static_summary=(
                        f"entry={entry.model_dump() if entry else None}; "
                        f"signature={primary_sym.signature if primary_sym else None}; "
                        f"complexity={complexity}; network_upload={has_network_upload}"
                    ),
                    call_paths=call_chain,
                    dependencies=dep_names,
                    local_only=request.local_only,
                )
                if llm_eval:
                    if llm_eval.summary.strip():
                        cand.summary = llm_eval.summary.strip()[:500]
                    if llm_eval.adaptation_ideas:
                        cand.adaptation_ideas = [str(x).strip()[:240] for x in llm_eval.adaptation_ideas if str(x).strip()][:4]
                    verdict_map = {v.requirement_id: v for v in llm_eval.verdicts}
                    for f in findings:
                        lv = verdict_map.get(f.requirement_id)
                        if not lv:
                            continue
                        if f.verdict == "unknown" and lv.verdict in {"supported", "contradicted"} and lv.cited_source_ids:
                            f.verdict = lv.verdict  # type: ignore[assignment]
                            f.reason = lv.reason
                            f.sources = lv.cited_source_ids
                            f.evidence_type = "inference"
                        elif f.verdict == "supported" and lv.verdict == "supported" and lv.reason and lv.cited_source_ids:
                            f.reason = f"{f.reason} AI analysis: {lv.reason}"
                    for note in llm_eval.hidden_notes[:2]:
                        if note and note not in cand.caveats:
                            cand.caveats.append(f"AI note: {note}")

            cand.findings = findings
            contexts.append(ctx)
            all_sources.extend(cand_sources)
            all_discoveries.extend(discoveries)
            inspected_ids.extend(s.id for s in cand_sources)

        if progress:
            await progress("active", "analyze", "Running integration simulation, feature gaps, and dependency risks", "all")

        interfaces = simulate_interfaces(contexts)
        gaps = build_feature_gaps(requirements, contexts, interfaces)
        perf = build_performance_comparisons(contexts)
        dep_risks = all_dep_risks
        bvr, arch_map, proposed_steps = build_reuse_and_architecture(
            request, requirements, contexts, interfaces, gaps
        )

        # Layer-3 AI Fin: compact cross-repo comparison synthesis grounded strictly in verified findings
        ai_synthesis: str | None = None
        if self.llm.status(local_only=request.local_only).available and contexts:
            digests = [
                {
                    "id": c.candidate.id,
                    "repository": c.candidate.repository,
                    "language": c.candidate.language,
                    "analysis_mode": c.candidate.analysis_mode,
                    "license": c.candidate.license or "unknown",
                    "required_deps": [d.name for d in c.candidate.dependencies if d.kind == "required"][:6],
                    "entry": c.candidate.entry.model_dump() if c.candidate.entry else None,
                    "verdicts": [
                        {"req": f.requirement_id, "v": f.verdict, "sources": f.sources[:2]}
                        for f in c.candidate.findings
                    ],
                    "summary": c.candidate.summary,
                }
                for c in contexts[:5]
            ]
            ai_synthesis = await self.llm.synthesize_comparison(
                query=request.query,
                candidate_digests=digests,
                local_only=request.local_only,
            )

        if self.llm.last_error:
            all_limitations.append(f"AI note: {redact_secrets(self.llm.last_error)}.")

        if request.local_only:
            all_limitations.append("local_only=True: remote AI reasoning was skipped.")
        elif not self.llm.status(local_only=False).available:
            all_limitations.append("No LLM provider key configured; semantic findings rely on deterministic static analysis and mark unproved requirements unknown.")

        open_questions = [
            "Verify repository license terms before reusing code."
        ]
        for u in unresolved[:3]:
            open_questions.append(f"Unresolved call: {u}")

        mentions_decorators = illustrative or any(
            "decorator" in r.text.lower() for r in requirements
        )
        review_cases = [
            (
                "Confirm every cited permalink opens the exact decorator-inclusive line range at the pinned commit."
                if mentions_decorators
                else "Confirm every cited permalink opens the exact line range at the pinned commit."
            ),
            "Confirm preference weight changes recompute scores without altering underlying source citations.",
        ]

        duration_ms = int((time.monotonic() - t0) * 1000)
        report = EvidenceReport(
            requirements=requirements,
            candidates=[c.candidate for c in contexts],
            sources=all_sources,
            discoveries=all_discoveries,
            interfaces=interfaces,
            coverage=CoverageEvidence(
                inspected=inspected_ids,
                unresolved=unresolved,
                stop_reason=stop_reason,
                inspected_paths=list(dict.fromkeys(inspected_paths)),
                search_queries=search_queries or [],
            ),
            limitations=list(dict.fromkeys(all_limitations)),
            illustrative=illustrative,
            build_vs_reuse=bvr,
            feature_gaps=gaps,
            performance=perf,
            dependency_risks=dep_risks,
            architecture_map=arch_map,
            proposed_steps=proposed_steps,
            open_questions=open_questions,
            review_cases=review_cases,
            metrics=CostMetrics(
                duration_ms=duration_ms,
                github_requests=github_requests,
                files_inspected=len(inspected_paths),
                llm_calls=self.llm.calls_made,
                cache_hits=cache_hits,
                local_only=request.local_only,
                ai_provider=self.llm.provider_name if not request.local_only else None,
            ),
            ai_synthesis=ai_synthesis,
        )
        return EvidenceValidator.enforce_report_integrity(report), cache_hits

    @staticmethod
    def _symbol_tokens(name: str) -> set[str]:
        import re

        parts = re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+", name)
        return {p.lower() for p in parts if p}

    @staticmethod
    def _pick_entry_symbol(
        snap: RepositorySnapshot,
        all_symbols: list[tuple[str, Symbol | MultiLangSymbol]],
        query_terms: list[str] | None = None,
        target_paths: list[str] | None = None,
    ) -> tuple[str | None, Symbol | MultiLangSymbol | None, str]:
        if not all_symbols:
            return None, None, snap.scope

        terms = {t.lower() for t in (query_terms or []) if len(t) >= 3}
        norm_targets = [p.lower().rstrip("/") for p in (target_paths or []) if p.strip()]
        target_basenames = {p.rsplit("/", 1)[-1] for p in norm_targets if "." in p.rsplit("/", 1)[-1]}

        scored: list[tuple[int, str, Symbol | MultiLangSymbol, str]] = []
        for path, sym in all_symbols:
            if sym.kind in {"ClassDef", "class_declaration", "interface_declaration", "type_declaration"}:
                continue
            code = snap.files.get(path, "")
            code_lines = code.splitlines()
            sym_code = "\n".join(code_lines[max(0, sym.start_line - 1) : sym.end_line])
            path_lower = path.lower()
            basename = path_lower.rsplit("/", 1)[-1]
            tokens = RepositoryAnalyzer._symbol_tokens(sym.name)
            s = 0
            inferred_scope = "all"

            # Strong match when user specifies a target file/folder in their Flow & Plan slot
            if norm_targets:
                if path_lower in norm_targets:
                    s += 90
                elif basename in target_basenames:
                    s += 45
                elif any(path_lower.startswith(f"{t}/") for t in norm_targets):
                    s += 35

            if "github.com" in sym_code and (
                "blob/" in sym_code.lower()
                or "#l" in sym_code.lower()
                or ("blob" in sym_code.lower() and "quote" in sym_code.lower())
            ):
                s += 50
                inferred_scope = "link"
            if "ast.walk" in sym_code or "FunctionDef" in sym_code or "AsyncFunctionDef" in sym_code:
                s += 50
                inferred_scope = "extract"
            # Word-boundary token matching prevents false hits like "triggerBlink" matching "link"
            # or "extract_zipped_paths" matching an AST extractor
            if (tokens & {"scan", "extract", "spans", "definitions"}) and ("ast" in code or "FunctionDef" in code):
                s += 25
                if inferred_scope == "all":
                    inferred_scope = "extract"
            if (tokens & {"permalink", "link"}) and ("github" in code.lower() or "blob" in code.lower()):
                s += 25
                if inferred_scope == "all":
                    inferred_scope = "link"

            # Prefer core HTTP client/API modules over internal transport/URL-prep helpers
            wants_transport = bool(terms & {"transport", "asgi", "wsgi", "mock"})
            wants_url_prep = bool(terms & {"permalink", "url", "quote", "blob"})
            if not wants_transport and any(
                seg in path_lower for seg in ("/_transports/", "/transports/", "asgi.py", "wsgi.py")
            ):
                s -= 28
            if not wants_url_prep and sym.name.lower() in {"prepare_url", "parse_url"}:
                s -= 22
            if (terms & {"http", "client", "request", "async", "timeout"}) and basename in {
                "client.py",
                "_client.py",
                "sessions.py",
                "api.py",
                "_api.py",
            }:
                s += 24
            if (terms & {"http", "client", "request", "async"}) and (
                tokens & {"request", "send", "get", "post", "fetch", "stream"}
            ):
                s += 12

            # Semantic match against query + synonyms across symbol name, signature, path, docstring, calls
            haystack = " ".join(
                [
                    path_lower,
                    sym.name.lower(),
                    sym.signature.lower(),
                    (getattr(sym, "docstring", "") or "").lower()[:300],
                    " ".join(sym.calls).lower(),
                ]
            )
            matches = sum(1 for t in terms if t in haystack)
            s += min(matches * 6, 36)

            if any(seg in path_lower for seg in ("tests/", "/tests/", "test_", ".test.", ".spec.", "docs/", "/docs/")):
                s -= 70
            if not basename.startswith("_") or basename in {"_client.py", "_api.py"}:
                s += 8
            if sym.is_async:
                s += 10
            if getattr(sym, "is_exported", False):
                s += 6
            if sym.is_internal:
                s -= 12
            scored.append((-s, path, sym, inferred_scope))

        if not scored:
            p, sym = all_symbols[0]
            return p, sym, snap.scope

        scored.sort(key=lambda item: (item[0], item[1], item[2].start_line))
        _, best_path, best_sym, inferred = scored[0]
        return best_path, best_sym, inferred

    @staticmethod
    def _infer_ts_capabilities(
        snap: RepositorySnapshot,
        ts_analyses: dict[str, TSFileAnalysis],
        primary_sym: MultiLangSymbol | Symbol | None,
        trace,
    ) -> tuple[bool | None, bool | None, str | None, str | None, bool | None]:
        if primary_sym is None:
            return None, None, None, None, None
        supports_async = True if primary_sym.is_async else None
        includes_decorators = True if getattr(primary_sym, "decorators", []) else None

        all_imports: set[str] = set()
        for path, fa in ts_analyses.items():
            if any(seg in path.lower() for seg in ("tests/", ".test.", ".spec.", "docs/", "examples/")):
                continue
            for imp in fa.imports:
                if not imp.startswith("."):
                    all_imports.add(imp.removeprefix("node:").split("/")[0].lower())

        uses_stdlib: bool | None = None
        if all_imports:
            uses_stdlib = all(imp in _JS_TS_BUILTINS for imp in all_imports)
        return supports_async, includes_decorators, None, None, uses_stdlib

    @staticmethod
    def _infer_capabilities(
        snap: RepositorySnapshot,
        py_analyses: dict[str, PythonFileAnalysis],
        primary_sym: Symbol | None,
        trace,
    ) -> tuple[bool | None, bool | None, str | None, str | None, bool | None]:
        if primary_sym is None:
            return None, None, None, None, None

        entry_code = snap.files.get(trace.entry_path, "") if trace else ""
        # Extract just the primary symbol lines + module context
        lines = entry_code.splitlines()
        sym_snippet = "\n".join(lines[max(0, primary_sym.start_line - 1) : primary_sym.end_line])

        supports_async: bool | None = None
        includes_decorators: bool | None = None
        emits_conv: str | None = None
        expects_conv: str | None = None

        if "FunctionDef" in sym_snippet or "AsyncFunctionDef" in sym_snippet:
            supports_async = "AsyncFunctionDef" in sym_snippet
            includes_decorators = "decorator_list" in sym_snippet
            emits_conv = "one_based_inclusive"
        elif trace and any("unavailable" in str(u.get("reason", "")).lower() for u in trace.unresolved_calls):
            supports_async = None
            includes_decorators = None

        if "github.com" in sym_snippet and "#L" in sym_snippet:
            if "start + 1" in sym_snippet or "[start, stop)" in sym_snippet:
                expects_conv = "zero_based_half_open"
            else:
                expects_conv = "one_based_inclusive"

        # Stdlib check across production inspected files (ignoring relative/internal modules & tests/docs)
        all_imports = set()
        for path, fa in py_analyses.items():
            if any(seg in path.lower() for seg in ("tests/", "test_", "docs/", "examples/")):
                continue
            all_imports.update(imp.split(".")[0] for imp in fa.imports if imp)
        from app.services.features import STDLIB_MODULES

        repo_short = snap.repository.rsplit("/", 1)[-1].lower()
        uses_stdlib: bool | None = None
        if all_imports:
            non_std = [
                imp for imp in all_imports
                if imp not in STDLIB_MODULES
                and imp.lower() != repo_short
                and not any(
                    p.startswith(f"{imp}/")
                    or p == f"{imp}.py"
                    or p.startswith(f"src/{imp}/")
                    or p == f"src/{imp}.py"
                    or f"/{imp}.py" in p
                    or f"/{imp}/" in p
                    for p in snap.files
                )
            ]
            uses_stdlib = len(non_std) == 0

        return supports_async, includes_decorators, emits_conv, expects_conv, uses_stdlib

    def _empty_report(
        self,
        request: JobRequest,
        requirements: list[Requirement],
        search_queries: list[str],
        reason: str,
        limitations: list[str],
        t0: float,
    ) -> EvidenceReport:
        return EvidenceReport(
            requirements=requirements,
            candidates=[],
            sources=[],
            discoveries=[],
            interfaces=[],
            coverage=CoverageEvidence(
                inspected=[],
                unresolved=[reason],
                stop_reason="Discovery did not produce inspectable repositories.",
                inspected_paths=[],
                search_queries=search_queries,
            ),
            limitations=limitations
            + [
                "GitHub repository discovery requires network access; private repositories require a read-only token."
            ],
            metrics=CostMetrics(
                duration_ms=int((time.monotonic() - t0) * 1000),
                github_requests=self.github.request_count,
                files_inspected=0,
                llm_calls=self.llm.calls_made,
                local_only=request.local_only,
                ai_provider=self.llm.provider_name if not request.local_only else None,
            ),
        )
