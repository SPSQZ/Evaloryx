# Evaloryx frontend

**Live App:** [evaloryx-1.onrender.com](https://evaloryx-1.onrender.com/) · **Backend API:** [evaloryx.onrender.com](https://evaloryx.onrender.com/)

**Person 2 owns the search experience, personalized scoring, comparisons, architecture map and project plan.** Built with React, TypeScript, Vite, and Tailwind CSS v4 in a **3-Step Matte Obsidian Glass Workspace** (`1 · Start` → `2 · Analyzing` → `3 · Report`).

Start with the [project overview](../README.md), the [shared API contract](../1_backend/README.md#shared-api-contract) and the [worked example](../examples/source-citations.json). Person 1 returns the source report. Person 2 derives and displays the plan. Evaloryx never clones, sets up, builds or executes candidate code or edits a user's project.

## Search experience

1. **Project brief.** Start with a text query. Accept optional feature lists, technology stack, folders and data flow. Separate mandatory requirements, adjustable preferences and editable assumptions.
2. **Adaptive Search.** Show repository discovery, files and symbols being inspected, unresolved calls and the specific gap behind a follow-up search. Show why the search stopped and which sources were inaccessible.
3. **Evidence Traceability.** Make each finding open the cited lines at the pinned revision. Let the user follow a call from entry point to helper. Separate documentation, source observations, AI inferences and proposed work.
4. **Comparison.** Group results by requirement, then by implementation. Two functions in the same repository may deserve different verdicts. Show a compact profile with behavior, dependencies, complexity, constraints, caveats and relevant files.
5. **Unified Flow & Plan (Architecture Mapping).** Keep one ordered flow across the full job lifecycle—an optional blueprint before search (serialized into `project.modules` and `project.data_flow`), live card highlighting during SSE (plus auto-inserted roles from Adaptive Search), and an interactive plan after search. Clicking a card edits its target path or swaps eligible candidates locally; changing required behavior, an interface or a pinned repo marks it stale for re-analysis. Label `User slot` vs `Suggested by Evaloryx`, and `Existing file` vs `Proposed file`, alongside conflicts and unknowns. Provide the same information in an ordered text plan.

## Seven main features in the report

| Feature | What to show |
| --- | --- |
| **Multi-Repository Composition** | A selected function for each role, alternatives and the connections that still require work. |
| **Build vs. Reuse Analyzer** | Compare adopting a component, adapting it and writing a small replacement. Explain maintenance trade-offs and assumptions behind effort estimates. |
| **Integration Simulator** | Show each producer's output beside the consumer's input. Mark `direct`, `adapter`, `conflict` or `unknown`. Describe the proposed change. Call this a static assessment. |
| **Feature Gap Analyzer** | A requirement-by-requirement coverage table with the next action for each gap. |
| **Performance Arena** | Compare equivalent tasks by theoretical time, auxiliary space and output size. Explain assumptions. Never display estimates as measured runtime results. |
| **Dependency Risk Analyzer** | Show required and optional dependencies, version conflicts, license questions and maintenance evidence. Keep unavailable information visible. |
| **Hidden Capability Discovery** | Link useful undocumented functions to their definitions. Pair conflicting README claims with the code that challenges them. |

## Ranking rules

**Personalized Scoring** applies separately to each role. Consider its own requirements and those scoped to `all`. A link formatter should never lose points for skipping a preference that only applies to a parser.

| Required findings | Display | Treatment |
| --- | --- | --- |
| Any `contradicted` | Conflict | Show the conflicting lines and exclude that option. |
| No conflict, but at least one `unknown` or missing finding | Needs evidence | Keep separate from eligible matches. Explain what would resolve it. |
| All `supported` | Eligible | Apply preference weights. |

- Each applicable preference has a nonnegative user weight, defaulting to 1. Add the weights of supported preferences for **earned** points. Sum all applicable preference weights for **possible** points. Show both. Unknowns earn no credit and remain visibly distinct from contradictions.
- Keep equal scores tied. With zero possible points, present eligible options without a preference ranking. Avoid comparing scores across roles.
- Check connections before proposing a combination. Exclude conflicting connections, label proposed adapters, and leave unresolved connections open. If no suitable option exists, show the gap and suggested next step.
- Recompute ranking, connections, coverage and affected plan steps when the user changes priorities. Reuse the **Knowledge Index** through Person 1's API for unchanged evidence. A change in required behavior, project assumptions or source revision needs fresh analysis.

## From source findings to the project plan

The fictional [example](../examples/source-citations.json) shows how to add source links to Evaloryx itself. Give decorator context weight 2 and standard-library use weight 1. Supporting async definitions and keeping source local are mandatory for the extractor.

| Role | Source assessment | Result |
| --- | --- | --- |
| Extractor A | A metrics helper sends source to an external service despite a local-only claim. | Conflict. Show both the README and helper. |
| Extractor B | An undocumented helper handles sync and async definitions and includes decorators. | 3/3. Preferred. |
| Extractor C | Only regular function definitions match. | Conflict. |
| Extractor E | Handles both kinds of definition but starts below the decorators. | 1/3. Ties with B if decorator weight is zero. |
| Link builder D | Formats pinned links with encoded paths using the standard library. | 1/1. Needs a range adapter. |

**Proposed data flow**

```text
Pinned Python file
  -> 1_backend/analysis/spans.py     B returns lines 18 through 23
  -> 1_backend/citations.py          D receives [17, 23) and emits #L18-L23
  -> 2_frontend/SourceCitation.tsx   Show get_job with its route decorator
```

The [route example](../README.md#one-line-changes-the-result) shows why the first line matters. Preserve the original inclusive line numbers when displaying a finding. The backend handles D's offset conversion. For a GitHub-only project, compare D with writing a small formatter directly.

### Project coverage

| Status | When it applies | Example |
| --- | --- | --- |
| `full` | The selected implementation covers the behavior under stated assumptions. | B covers R1. B and D support R3 on the inspected paths. |
| `partial` | A known part still needs adaptation. | R2 needs the range adapter between B and D. |
| `missing` | The inspected options leave a specific task uncovered. | R4 needs a React citation component. |
| `unknown` | Incomplete evidence prevents a decision. | A's parser is inaccessible. |

A gap in the inspected options does not establish that no solution exists elsewhere. Keep unknowns separate from confirmed gaps. Avoid claiming the whole project is covered when individual components still need to be connected.

### Plan fields

Use `weights`, `ranking` and `choices` to explain selection. Show `coverage` per requirement and ordered `steps` with target path, action, related requirement IDs, evidence IDs and instructions. For custom work, cite the user's requirement. Close with the `alternative`, `open_questions` and `review` cases. Mark expected outcomes as proposals. Never present them as executed tests.

## API and handoff

| Endpoint | UI behavior |
| --- | --- |
| `POST /jobs` | Send the query, constraints, preferences and optional project context. Save the returned `job_id`. |
| `GET /jobs/{id}` | Restore `status`, `stage` and any `error` (`string \| null`) on refresh or after a disconnect. |
| `GET /jobs/{id}/events` | Use EventSource for `status`, `stage`, `message` and optional `scope`. Highlight matching flow cards live and handle repeat visits to `discover`, `inspect`, `analyze` and `report`. |
| `GET /jobs/{id}/report` | Read `requirements`, `candidates`, `sources` (JSON array indexed locally by `id`), `discoveries`, `interfaces`, `coverage` and `limitations`. Handle HTTP `409` while running and `500` on failure. Derive the plan locally. |

Join each source ID to its candidate for the repository and commit. Use the backend's optional validated `permalink` for real sources and `kind` (`doc`, `code`, `manifest`) when supplied. Show the bundled lines for illustrative data. Never fabricate links for an unresolved source.

Use explicit status values in ranking: `eligible`, `needs_evidence` (displayed as *Needs evidence*) and `conflict`.

## Setup and run locally

```bash
cd 2_frontend
npm install
npm run dev
```

Open `http://localhost:5173`. By default the UI talks to `http://127.0.0.1:8000` (override at build time with `VITE_API_BASE_URL` or edit the backend URL inside the top-right **System Status** popover).

### Scripts

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start Vite dev server on port `5173` |
| `npm run typecheck` | Run strict TypeScript check (`tsc --noEmit`) |
| `npm run test` | Run Vitest unit tests (`src/planner.test.ts` — 8 tests) |
| `npm run build` | Typecheck and produce production bundle in `dist/` |

### Workspace Flow (3 Steps)

1. **`1 · Start`** — Drag-and-drop Universal Input (`.md`, `.mmd`, `.json`, `.txt`, GitHub URLs), unapplied-paste warning, `Local only` toggle (defaults to off when AI is configured), `Filters`, single **`Try Demo`** button, **`Fast Scout`**, **`Deep Search →`**, plus collapsible `Architecture Flow & Slots` and `Offline Code Index Search`.
2. **`2 · Analyzing`** — Live SSE progress pipeline + evolving `UnifiedFlow` cards (auto-advances to Report when complete).
3. **`3 · Report`** — Glowing **10-Second Decision Summary** (with grounded **AI Comparison Memo** + `.md` / `.json` export), **5 proof tabs** (`Compare & Score`, `Evidence & Code` with inline cited source chips, `Flow & Swap`, `Risks & Reuse`, and `Code Search`), plus collapsed **Audit Trail**.

### Structure

- `src/types.ts` — Strict TypeScript types mirroring `1_backend/app/core/models.py` and `openapi.json`
- `src/api.ts` — Typed REST client (`/ready`, `/inputs/parse`, `/scout`, `/index/search`, `/jobs`, `/jobs/{id}`, `/jobs/{id}/events`, `/jobs/{id}/report`, `/demo/citation-case-study`, `/examples/source-citations`)
- `src/planner.ts` — Pure client-side Personalized Scoring, edge resolution, coverage derivation, counterfactual swap impacts, and slot merging
- `src/exportReport.ts` — Markdown and JSON report export helpers
- `src/components/` — `BriefForm`, `ScoutLeadsPanel`, `UnifiedFlow`, `SearchProgress`, `DecisionSummaryCard`, `PriorityControls`, `RankingView`, `EvidencePanel`, `SwapImpactPanel`, `IntegrationPanel`, `PlanView`, `BackendDetails`, `IndexSearchPanel`, `HelpTip`, `StatusBadge`, `SourceChip`

## Handoff

Use React, TypeScript, Tailwind CSS and EventSource. Work on `feat/frontend-...` branches and coordinate contract changes in a pull request. With Person 1, review a tie, a decorator weight of zero, a missing helper and a priority change. Check that reranking leaves the cited lines unchanged.
