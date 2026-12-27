# Evaloryx — Person 1 → Person 2 Frontend Integration Handoff

**Current Frontend Status (`2_frontend/`)**: Only [2_frontend/README.md](../2_frontend/README.md) exists in the repository; no React/TypeScript files have been created yet.

This document gives Person 2 exact API contracts, live payload examples, SSE streaming rules, and ranking integration notes matching [openapi.json](openapi.json) and [examples/source-citations.json](../examples/source-citations.json).

---

## 1. Base URL & Health Checks

- Local backend URL: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json` (frozen copy in `1_backend/openapi.json`)
- Health: `GET /health` → `{"status": "ok"}`
- Readiness: `GET /ready` → `{"status": "ready", "storage": "SQLiteStorage", "github_token_configured": false, "llm_provider": null, "llm_available": false, "treesitter_extensions": [".go", ".java", ".js", ".jsx", ".ts", ".tsx"]}`

---

## 2. Primary Job Workflow

### Step 1 — Create Job (`POST /jobs`)
Returns `202 Accepted` with `{"job_id": "<uuid>"}`.

```json
{
  "query": "Add clickable GitHub source citations to my FastAPI and React code search app.",
  "required": [
    "Locate regular and async Python function definitions with start and end lines.",
    "Link to the selected lines at the exact GitHub commit, including paths with spaces.",
    "Process supplied source text locally without cloning, executing or uploading it.",
    "Show a clickable source citation beside each finding in React."
  ],
  "preferred": [
    "Include decorators in the highlighted range.",
    "Prefer the Python standard library."
  ],
  "project": {
    "stack": ["Python 3.11", "FastAPI", "React", "TypeScript"],
    "modules": ["1_backend/", "2_frontend/"],
    "data_flow": "The backend receives Python source text, repository, pinned SHA and file path."
  },
  "repositories": [
    "https://github.com/pallets/itsdangerous",
    "https://github.com/encode/httpx"
  ],
  "local_only": false,
  "slots": []
}
```

### Step 2 — Stream Live Progress (`GET /jobs/{id}/events`)
Standard `EventSource` SSE stream. Each event includes an `id:` line so browser reconnects with `Last-Event-ID` resume without repeating or dropping events.

```text
id: 1
data: {"id": 1, "status": "active", "stage": "discover", "message": "Job accepted; preparing repository discovery", "scope": "all"}

id: 2
data: {"id": 2, "status": "active", "stage": "inspect", "message": "Fetching 10 pinned files from encode/httpx@e347fb5", "scope": "extract"}
```

- `stage`: `"discover" | "inspect" | "analyze" | "report"`
- `scope`: `"all" | "extract" | "link" | "view"` (use to highlight matching Flow & Plan cards live).

### Step 3 — Recover Status (`GET /jobs/{id}`)
Returns `200`:
```json
{
  "job_id": "4bf2bd0f-814b-4669-8f05-117b473c7394",
  "status": "complete",
  "stage": "report",
  "error": null
}
```

### Step 4 — Fetch Evidence Report (`GET /jobs/{id}/report`)
- Returns `409 Conflict` while `queued` or `active`.
- Returns `500 Internal Server Error` if `failed`.
- Returns `200 OK` with `EvidenceReport`:
  - **Core 7 contract keys** (100% aligned with `examples/source-citations.json`):
    1. `requirements`: `[{ id, scope, text, priority, origin, inputs, outputs, constraints }]`
    2. `candidates`: `[{ id, scope, repository, commit, entry: { path, symbol } | null, findings: [{ requirement_id, verdict, reason, sources, evidence_type }], complexity, caveats, dependencies, license, language }]`
    3. `sources`: `[{ id, candidate_id, path, symbol, start_line, end_line, lines, kind, permalink }]`
    4. `discoveries`: `[{ kind: "hidden" | "contradiction", candidate_id, reason, sources, symbol, visibility, call_path }]`
    5. `interfaces`: `[{ from, to, state: "direct" | "adapter" | "conflict" | "unknown", output, input, change, sources, risks }]`
    6. `coverage`: `{ inspected, unresolved, stop_reason, inspected_paths, search_queries }`
    7. `limitations`: `[string]`
  - **Additive 7-analyzer & architecture fields** (safe to consume directly or ignore):
    - `illustrative`: `boolean` (`false` for live GitHub jobs, `true` for `/demo/citation-case-study` and `/examples/source-citations`)
    - `build_vs_reuse`, `feature_gaps`, `performance`, `dependency_risks`, `architecture_map`, `proposed_steps`, `open_questions`, `review_cases`, `metrics`

---

## 3. Instant Demo Endpoints for Frontend Development (No Keys Needed)

- `GET /examples/source-citations`: Returns the exact static blueprint JSON (`examples/source-citations.json`).
- `POST /demo/citation-case-study`: Runs the live backend analyzer over the labeled fictional A–E fixtures (`illustrative: true`, `permalink: null`) so Person 2 can test contradiction cards, hidden capability cards, `B -> D` range adapters, and ranking tie-breakers immediately.

---

## 4. Ranking Integration Checklist for Person 2

1. **Index `sources` locally by `id`** and join each `source.candidate_id` to `candidates` for `repository` and `commit`.
2. **Never fabricate links**: render `<a href={source.permalink}>` only when `source.permalink !== null`. For illustrative fixtures (`permalink === null`), render `source.lines` inline.
3. **Apply Personalized Scoring locally** per `scope` (`extract`, `link`, `view`), including `scope === "all"` requirements:
   - Any required finding with `verdict === "contradicted"` → `"conflict"` (excluded).
   - No contradiction, but any required finding `unknown` or missing → `"needs_evidence"`.
   - All required findings `"supported"` → `"eligible"`, then sum user preference weights for `earned / possible`.
4. **Reranking is local**: changing preference weights recomputes `earned / possible` in React without calling `POST /jobs`; changing a required behavior, interface, or pinned repository triggers a fresh `POST /jobs`.
