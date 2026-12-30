// Strict TypeScript contracts mirroring Evaloryx/1_backend/app/core/models.py & openapi.json

export type Priority = "required" | "preferred";
export type Verdict = "supported" | "contradicted" | "unknown";
export type Origin = "user" | "control" | "assumption";
export type SourceKind = "doc" | "code" | "manifest";
export type InterfaceState = "direct" | "adapter" | "conflict" | "unknown";
export type GapStatus = "full" | "partial" | "missing" | "unknown";
export type JobLifecycle = "queued" | "active" | "complete" | "failed";
export type JobStage = "discover" | "inspect" | "analyze" | "report";
export type EvidenceType = "observation" | "inference" | "unknown";
export type RankingStatus = "eligible" | "needs_evidence" | "conflict";
export type FileKind = "existing" | "proposed";

export interface BlueprintSlot {
  id: string | null;
  scope: string | null;
  label: string | null;
  repository: string | null;
  target_path: string | null;
  required_behavior: string | null;
}

export interface ProjectContext {
  stack: string[];
  modules: string[];
  data_flow: string;
}

export interface JobRequest {
  query: string;
  required: string[];
  preferred: string[];
  project: ProjectContext;
  repositories: string[];
  local_only: boolean;
  slots: BlueprintSlot[];
  max_repositories: number | null;
  idempotency_key?: string | null;
}

export interface JobCreated {
  job_id: string;
}

export interface JobStatus {
  job_id: string;
  status: JobLifecycle;
  stage: JobStage | null;
  error: string | null;
}

export interface JobEvent {
  id?: number | null;
  status: JobLifecycle | string;
  stage: JobStage | string;
  message: string;
  scope?: string | null;
}

export interface ReadinessResponse {
  status: string;
  storage: string;
  github_token_configured: boolean;
  llm_provider: string | null;
  llm_available: boolean;
  treesitter_extensions: string[];
}

export interface Requirement {
  id: string;
  scope: string;
  text: string;
  priority: Priority;
  origin: Origin;
  inputs?: string[];
  outputs?: string[];
  constraints?: string[];
}

export interface SourceRecord {
  id: string;
  candidate_id: string;
  path: string;
  symbol: string | null;
  start_line: number;
  end_line: number;
  lines: string[];
  kind?: SourceKind;
  permalink?: string | null;
}

export interface CandidateFinding {
  requirement_id: string;
  verdict: Verdict;
  reason: string;
  sources: string[];
  evidence_type?: EvidenceType;
}

export interface CandidateEntry {
  path: string;
  symbol: string | null;
}

export interface DependencyItem {
  name: string;
  kind: "stdlib" | "required" | "optional" | "unknown";
  version_spec?: string | null;
  manifest?: string | null;
  note?: string | null;
}

export interface Candidate {
  id: string;
  scope: string;
  repository: string;
  commit: string;
  entry: CandidateEntry | null;
  findings: CandidateFinding[];
  complexity: string;
  caveats: string[];
  dependencies?: DependencyItem[];
  license?: string | null;
  language?: string | null;
  analysis_mode?: "ast" | "text_inspection" | "mixed" | null;
  summary?: string | null;
  adaptation_ideas?: string[];
}

export interface Discovery {
  kind: "hidden" | "contradiction";
  candidate_id: string;
  reason: string;
  sources: string[];
  symbol?: string | null;
  visibility?: "public" | "internal" | "unknown";
  call_path?: string[];
}

export interface InterfaceConnection {
  from: string;
  to: string;
  state: InterfaceState;
  output: string;
  input: string;
  change: string;
  sources: string[];
  risks?: string[];
}

export interface CoverageEvidence {
  inspected: string[];
  unresolved: string[];
  stop_reason: string;
  inspected_paths?: string[];
  search_queries?: string[];
}

export interface BuildVsReuseOption {
  scope: string;
  candidate_id: string | null;
  recommendation: "reuse" | "adapt" | "build" | "reject" | "needs_evidence";
  reuse_changes: string[];
  custom_alternative: string;
  dependencies: string[];
  maintenance_notes: string[];
  sources: string[];
}

export interface FeatureGapItem {
  requirement_id: string;
  scope: string;
  status: GapStatus;
  summary: string;
  next_action: string;
  sources: string[];
}

export interface PerformanceComparison {
  scope: string;
  candidate_id: string;
  symbol: string | null;
  input_size: string;
  time_complexity: string;
  space_complexity: string;
  output_size: string;
  bottlenecks: string[];
  assumptions: string[];
  sources: string[];
}

export interface DependencyRiskSummary {
  candidate_id: string;
  repository: string;
  required_dependencies: string[];
  optional_dependencies: string[];
  stdlib_only: boolean | null;
  license_evidence: string;
  conflicts: string[];
  unknowns: string[];
  maintenance_notes: string[];
  sources: string[];
}

export interface ArchitectureNode {
  scope: string;
  role_label: string;
  origin: "user_slot" | "suggested_by_evaloryx";
  target_path: string;
  path_status: "existing_file" | "proposed_file";
  selected_candidate_id: string | null;
  action: "reuse" | "adapt" | "build" | "review";
  inputs: string[];
  consumers: string[];
  boundary_changes: string[];
  sources: string[];
}

export interface ProposedStep {
  order: number;
  target: string;
  path_status?: "existing_file" | "proposed_file";
  action: "reuse" | "adapt" | "build" | "review";
  requirements: string[];
  sources: string[];
  detail: string;
}

export interface CostMetrics {
  duration_ms: number;
  github_requests: number;
  files_inspected: number;
  llm_calls: number;
  cache_hits: number;
  local_only: boolean;
  ai_provider: string | null;
}

export interface EvidenceReport {
  requirements: Requirement[];
  candidates: Candidate[];
  sources: SourceRecord[];
  discoveries: Discovery[];
  interfaces: InterfaceConnection[];
  coverage: CoverageEvidence;
  limitations: string[];
  illustrative?: boolean;
  build_vs_reuse?: BuildVsReuseOption[];
  feature_gaps?: FeatureGapItem[];
  performance?: PerformanceComparison[];
  dependency_risks?: DependencyRiskSummary[];
  architecture_map?: ArchitectureNode[];
  proposed_steps?: ProposedStep[];
  open_questions?: string[];
  review_cases?: string[];
  metrics?: CostMetrics | null;
  ai_synthesis?: string | null;
}

export interface IllustrativeExamplePayload {
  illustrative: boolean;
  request: Partial<JobRequest>;
  report: EvidenceReport;
  plan?: {
    weights?: Record<string, number>;
    choices?: string[];
    alternative?: string;
    open_questions?: string[];
    review?: string[];
  };
}

// Local UI state types (never mutate backend report objects)

export interface FlowSlot {
  id: string;
  scope: string;
  label: string;
  target: string;
  fileKind: FileKind;
  origin: "user" | "evaloryx";
  pinnedRepo: string;
  behaviorNote: string;
  selectedCandidate: string | null;
  needsReanalysis: boolean;
  liveMessage: string;
}

export interface RankedCandidate {
  candidate: Candidate;
  findings: CandidateFinding[];
  status: RankingStatus;
  earned: number;
  possible: number;
  tied: boolean;
  missingRequired: string[];
}

export interface DerivedCoverageItem {
  requirement_id: string;
  scope: string;
  text: string;
  status: GapStatus;
  detail: string;
  sources: string[];
}

export interface DerivedStep {
  order: number;
  scope: string;
  target: string;
  pathKind: FileKind;
  action: "reuse" | "adapt" | "build" | "review" | "stale";
  requirements: string[];
  sources: string[];
  detail: string;
}

export interface DerivedPlan {
  rankingByRole: Record<string, RankedCandidate[]>;
  chosenByRole: Record<string, string[]>;
  coverage: DerivedCoverageItem[];
  steps: DerivedStep[];
}

export type InputFormatHint = "auto" | "text" | "markdown" | "json" | "mermaid" | "repo_url";

export interface ParseInputRequest {
  content: string;
  filename?: string | null;
  format_hint?: InputFormatHint;
  local_only?: boolean;
}

export interface ParsedInputResponse {
  detected_format: "text" | "markdown" | "json" | "mermaid" | "repo_url";
  query: string;
  required: string[];
  preferred: string[];
  stack: string[];
  modules: string[];
  repositories: string[];
  data_flow: string;
  slots: BlueprintSlot[];
  edges: Array<{ from: string; to: string; label: string }>;
  clarifying_questions: string[];
  warnings: string[];
}

export interface ScoutQuery {
  scope: string;
  kind: "domain_repo" | "code_signature" | "relaxed_fallback";
  query: string;
  rationale: string;
}

export interface ScoutLead {
  repository: string;
  url: string;
  description: string;
  language: string | null;
  stars: number;
  license: string | null;
  role_scope: string;
  match_reason: string;
  query_used: string;
  source: "github_repo_search" | "github_code_search";
  verified: false;
}

export interface ScoutResponse {
  leads: ScoutLead[];
  queries_run: ScoutQuery[];
  clarifying_questions: string[];
  limitations: string[];
  github_requests: number;
  duration_ms: number;
}

export interface IndexSearchHit {
  repo: string;
  commit_sha: string;
  path: string;
  symbols: string[];
  line_number: number;
  snippet: string;
  permalink: string | null;
}

export interface IndexSearchResponse {
  query: string;
  repo_filter: string | null;
  indexed_files_total: number;
  hits: IndexSearchHit[];
  engine: "sqlite_fts5" | "sqlite_like_fallback";
}

export interface SwapImpact {
  role: string;
  currentId: string;
  alternativeId: string;
  currentScore: string;
  alternativeScore: string;
  lostSupported: Array<{ requirement_id: string; text: string; reason: string }>;
  gainedSupported: Array<{ requirement_id: string; text: string; reason: string }>;
  interfaceNotes: string[];
}
