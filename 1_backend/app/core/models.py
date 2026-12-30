from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Priority = Literal["required", "preferred"]
Verdict = Literal["supported", "contradicted", "unknown"]
Origin = Literal["user", "control", "assumption"]
SourceKind = Literal["doc", "code", "manifest"]
InterfaceState = Literal["direct", "adapter", "conflict", "unknown"]
GapStatus = Literal["full", "partial", "missing", "unknown"]


class BlueprintSlot(BaseModel):
    """Optional Unified Flow & Plan slot supplied by the frontend."""

    id: str | None = None
    scope: str | None = None
    label: str | None = None
    repository: str | None = None
    target_path: str | None = None
    required_behavior: str | None = None


class ProjectContext(BaseModel):
    stack: list[str] = Field(default_factory=list)
    modules: list[str] = Field(default_factory=list)
    data_flow: str = ""


class JobRequest(BaseModel):
    query: str = Field(min_length=3, max_length=8000)
    required: list[str] = Field(default_factory=list)
    preferred: list[str] = Field(default_factory=list)
    project: ProjectContext = Field(default_factory=ProjectContext)
    repositories: list[str] = Field(
        default_factory=list,
        description="Optional GitHub repository URLs or owner/name identifiers",
    )
    local_only: bool = Field(
        default=False,
        description="When true, repository source code is never sent to remote LLM APIs.",
    )
    slots: list[BlueprintSlot] = Field(
        default_factory=list,
        description="Optional Unified Flow & Plan slots from Person 2's frontend.",
    )
    max_repositories: int | None = Field(default=None, ge=1, le=10)
    idempotency_key: str | None = Field(
        default=None,
        max_length=128,
        description="Optional deduplication key to reuse an existing active/recent job.",
    )


class Requirement(BaseModel):
    id: str
    scope: str = "all"
    text: str
    priority: Priority
    origin: Origin = "user"
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class SourceRecord(BaseModel):
    id: str
    candidate_id: str
    path: str
    symbol: str | None = None
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    lines: list[str]
    kind: SourceKind = "code"
    permalink: str | None = None


class CandidateFinding(BaseModel):
    requirement_id: str
    verdict: Verdict
    reason: str
    sources: list[str] = Field(default_factory=list)
    evidence_type: Literal["observation", "inference", "unknown"] = "observation"


class CandidateEntry(BaseModel):
    path: str
    symbol: str | None = None


class DependencyItem(BaseModel):
    name: str
    kind: Literal["stdlib", "required", "optional", "unknown"]
    version_spec: str | None = None
    manifest: str | None = None
    note: str | None = None


class Candidate(BaseModel):
    id: str
    scope: str
    repository: str
    commit: str
    entry: CandidateEntry | None = None
    findings: list[CandidateFinding] = Field(default_factory=list)
    complexity: str = "Unknown from inspected source."
    caveats: list[str] = Field(default_factory=list)
    dependencies: list[DependencyItem] = Field(default_factory=list)
    license: str | None = None
    language: str | None = None
    analysis_mode: Literal["ast", "text_inspection", "mixed"] | None = None
    summary: str | None = None
    adaptation_ideas: list[str] = Field(default_factory=list)


class Discovery(BaseModel):
    kind: Literal["hidden", "contradiction"]
    candidate_id: str
    reason: str
    sources: list[str]
    symbol: str | None = None
    visibility: Literal["public", "internal", "unknown"] = "unknown"
    call_path: list[str] = Field(default_factory=list)


class InterfaceConnection(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: str = Field(alias="from")
    to: str
    state: InterfaceState
    output: str
    input: str
    change: str
    sources: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class CoverageEvidence(BaseModel):
    inspected: list[str] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
    stop_reason: str
    inspected_paths: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)


class BuildVsReuseOption(BaseModel):
    scope: str
    candidate_id: str | None = None
    recommendation: Literal["reuse", "adapt", "build", "reject", "needs_evidence"]
    reuse_changes: list[str] = Field(default_factory=list)
    custom_alternative: str
    dependencies: list[str] = Field(default_factory=list)
    maintenance_notes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class FeatureGapItem(BaseModel):
    requirement_id: str
    scope: str
    status: GapStatus
    summary: str
    next_action: str
    sources: list[str] = Field(default_factory=list)


class PerformanceComparison(BaseModel):
    scope: str
    candidate_id: str
    symbol: str | None = None
    input_size: str
    time_complexity: str
    space_complexity: str
    output_size: str
    bottlenecks: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class DependencyRiskSummary(BaseModel):
    candidate_id: str
    repository: str
    required_dependencies: list[str] = Field(default_factory=list)
    optional_dependencies: list[str] = Field(default_factory=list)
    stdlib_only: bool | None = None
    license_evidence: str
    conflicts: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    maintenance_notes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ArchitectureNode(BaseModel):
    scope: str
    role_label: str
    origin: Literal["user_slot", "suggested_by_evaloryx"]
    target_path: str
    path_status: Literal["existing_file", "proposed_file"]
    selected_candidate_id: str | None = None
    action: Literal["reuse", "adapt", "build", "review"]
    inputs: list[str] = Field(default_factory=list)
    consumers: list[str] = Field(default_factory=list)
    boundary_changes: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ProposedStep(BaseModel):
    order: int
    target: str
    path_status: Literal["existing_file", "proposed_file"] = "proposed_file"
    action: Literal["reuse", "adapt", "build", "review"]
    requirements: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    detail: str


class CostMetrics(BaseModel):
    duration_ms: int = 0
    github_requests: int = 0
    files_inspected: int = 0
    llm_calls: int = 0
    cache_hits: int = 0
    local_only: bool = False
    ai_provider: str | None = None


class EvidenceReport(BaseModel):
    requirements: list[Requirement]
    candidates: list[Candidate]
    sources: list[SourceRecord]
    discoveries: list[Discovery]
    interfaces: list[InterfaceConnection]
    coverage: CoverageEvidence
    limitations: list[str] = Field(default_factory=list)
    illustrative: bool = False
    build_vs_reuse: list[BuildVsReuseOption] = Field(default_factory=list)
    feature_gaps: list[FeatureGapItem] = Field(default_factory=list)
    performance: list[PerformanceComparison] = Field(default_factory=list)
    dependency_risks: list[DependencyRiskSummary] = Field(default_factory=list)
    architecture_map: list[ArchitectureNode] = Field(default_factory=list)
    proposed_steps: list[ProposedStep] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    review_cases: list[str] = Field(default_factory=list)
    metrics: CostMetrics | None = None
    ai_synthesis: str | None = None


class JobCreated(BaseModel):
    job_id: str


class JobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "active", "complete", "failed"]
    stage: Literal["discover", "inspect", "analyze", "report"] | None = None
    error: str | None = None


class JobEvent(BaseModel):
    id: int | None = None
    status: str
    stage: str
    message: str
    scope: str | None = None


class ParseInputRequest(BaseModel):
    content: str = Field(min_length=1, max_length=120_000)
    filename: str | None = Field(default=None, max_length=200)
    format_hint: Literal["auto", "text", "markdown", "json", "mermaid", "repo_url"] = "auto"
    local_only: bool = False


class ParsedInputResponse(BaseModel):
    detected_format: Literal["text", "markdown", "json", "mermaid", "repo_url"]
    query: str
    required: list[str] = Field(default_factory=list)
    preferred: list[str] = Field(default_factory=list)
    stack: list[str] = Field(default_factory=list)
    modules: list[str] = Field(default_factory=list)
    repositories: list[str] = Field(default_factory=list)
    data_flow: str = ""
    slots: list[BlueprintSlot] = Field(default_factory=list)
    edges: list[dict[str, str]] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ScoutQuery(BaseModel):
    scope: str = "all"
    kind: Literal["domain_repo", "code_signature", "relaxed_fallback"] = "domain_repo"
    query: str
    rationale: str


class ScoutLead(BaseModel):
    repository: str
    url: str
    description: str = ""
    language: str | None = None
    stars: int = 0
    license: str | None = None
    role_scope: str = "all"
    match_reason: str
    query_used: str
    source: Literal["github_repo_search", "github_code_search"] = "github_repo_search"
    verified: Literal[False] = False


class ScoutResponse(BaseModel):
    leads: list[ScoutLead] = Field(default_factory=list)
    queries_run: list[ScoutQuery] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    github_requests: int = 0
    duration_ms: int = 0


class IndexSearchHit(BaseModel):
    repo: str
    commit_sha: str
    path: str
    symbols: list[str] = Field(default_factory=list)
    line_number: int = Field(ge=1)
    snippet: str
    permalink: str | None = None


class IndexSearchResponse(BaseModel):
    query: str
    repo_filter: str | None = None
    indexed_files_total: int = 0
    hits: list[IndexSearchHit] = Field(default_factory=list)
    engine: Literal["sqlite_fts5", "sqlite_like_fallback"] = "sqlite_fts5"
