import type { FlowSlot } from "../types";

export interface SearchExample {
  id: string;
  title: string;
  query: string;
  required: string[];
  preferred: string[];
  repositories: string[];
  stack: string[];
  slotLabel: string;
  slotScope: string;
  slotTarget: string;
}

export const SEARCH_EXAMPLES: SearchExample[] = [
  {
    id: "python",
    title: "Python + FastAPI: HTTP client",
    query:
      "Find reusable Python HTTP request handling for a FastAPI service. Inspect async calls, timeouts, error propagation and dependencies.",
    required: [
      "Support asynchronous HTTP requests.",
      "Allow a request timeout to be configured.",
    ],
    preferred: [
      "Prefer fewer required dependencies.",
      "Prefer a small integration surface.",
    ],
    repositories: ["encode/httpx", "psf/requests"],
    stack: ["Python", "FastAPI"],
    slotLabel: "External API client",
    slotScope: "all",
    slotTarget: "1_backend/client.py",
  },
  {
    id: "typescript",
    title: "React + TypeScript: browser requests",
    query:
      "Find reusable request cancellation and retry handling for a React dashboard fetching external API data. Compare TypeScript integration and dependencies.",
    required: ["Support request cancellation."],
    preferred: [
      "Prefer configurable retry behavior.",
      "Prefer fewer required dependencies.",
    ],
    repositories: ["sindresorhus/ky", "axios/axios"],
    stack: ["React", "TypeScript"],
    slotLabel: "Browser HTTP client",
    slotScope: "all",
    slotTarget: "2_frontend/src/api.ts",
  },
  {
    id: "parser",
    title: "Python code explorer: parsing",
    query:
      "Find Python source parsing helpers for a code explorer. Inspect function locations and syntax-error handling without executing the supplied source.",
    required: [
      "Locate Python function definitions.",
      "Report syntax errors without executing the source.",
    ],
    preferred: [
      "Include decorators in function ranges.",
      "Prefer fewer required dependencies.",
    ],
    repositories: ["jedi/jedi", "davidhalter/parso"],
    stack: ["Python", "FastAPI", "React"],
    slotLabel: "Source parser",
    slotScope: "extract",
    slotTarget: "1_backend/analysis/parser.py",
  },
];

export function createDefaultSlot(example: SearchExample = SEARCH_EXAMPLES[0]): FlowSlot {
  return {
    id: `slot-${example.slotScope}`,
    scope: example.slotScope,
    label: example.slotLabel,
    target: example.slotTarget,
    fileKind: "proposed",
    origin: "user",
    pinnedRepo: "",
    behaviorNote: "",
    selectedCandidate: null,
    needsReanalysis: false,
    liveMessage: "",
  };
}

export const FIELD_HELP = {
  apiBase:
    "Address of the running Evaloryx FastAPI server (default http://127.0.0.1:8000). Status is read from GET /ready.",
  repositories:
    "GitHub repos (owner/repo or URL) to inspect, one per line. Leave blank for auto-discovery (requires GITHUB_TOKEN for best results).",
  maxRepos:
    "Upper bound on repositories inspected (1–5 in the UI; backend cap also applies). Entering 1 repo with limit 2 does not add another.",
  localOnly:
    "Disables remote LLM calls so repository source text never leaves to external AI APIs. GitHub files are still fetched read-only.",
  query:
    "Describe the feature or project need, its inputs/outputs, and how it fits your app. Focused feature queries give cleaner evidence.",
  required:
    "Must-have behaviors, one per line. Contradicted items exclude a candidate; unknown items place it in Needs evidence.",
  preferred:
    "Nice-to-have qualities, one per line. Ranked only among eligible candidates using your client-side weights.",
  stack:
    "Intended technologies for your project. Used as planning context; Evaloryx never installs or runs candidate code.",
  modules:
    "Target folders where you plan to integrate selected pieces. Editing Flow & Plan slots keeps this in sync.",
  dataFlow:
    "How your components connect. Auto-updated from Flow & Plan slots; never triggers code execution.",
  slotScope:
    "Groups requirements and candidates by role (e.g. all, extract, link, view). Custom roles are allowed; backend matching is heuristic.",
  slotTarget:
    "Proposed or existing target file path for your plan. Editing it updates the local plan only — Evaloryx never edits your repo.",
  slotRepo:
    "Optional repository URL/name to inspect for this slot. Changing it after a report marks the slot stale for re-analysis.",
  slotBehavior:
    "Optional additional must-have behavior for this slot. Changing it after a report marks the slot stale for re-analysis.",
} as const;
