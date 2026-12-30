# Evaloryx

**Deep code search and project planning before you write a single line.**

<p align="left">
  <a href="https://evaloryx-1.onrender.com/"><img src="assets/readme/btn-live-app.svg" alt="Live App" height="44" /></a>
  <a href="#quick-start"><img src="assets/readme/btn-quick-start.svg" alt="Quick Start" height="44" /></a>
  <a href="https://evaloryx.onrender.com/docs"><img src="assets/readme/btn-api-docs.svg" alt="API Docs" height="44" /></a>
  <a href="#seven-main-features"><img src="assets/readme/btn-features.svg" alt="Features" height="44" /></a>
  <a href="LICENSE"><img src="assets/readme/btn-license.svg" alt="MIT License" height="44" /></a>
</p>

<p align="left">
  <a href="https://evaloryx.onrender.com/ready"><img src="assets/readme/badge-status.svg" alt="Status: 100% Live" height="27" /></a>
  <img src="assets/readme/badge-event.svg" alt="Event: Zyrelyx Hackathon" height="27" />
  <img src="assets/readme/badge-ai.svg" alt="AI: Gemini 3.1 + OpenAI" height="27" />
  <img src="assets/readme/badge-safety.svg" alt="Safety: 100% Read-Only" height="27" />
  <img src="assets/readme/badge-languages.svg" alt="Languages: 30+ Supported" height="27" />
  <img src="assets/readme/badge-index.svg" alt="Index: SQLite FTS5" height="27" />
  <img src="assets/readme/badge-tests.svg" alt="Tests: 59 Passing" height="27" />
  <a href="LICENSE"><img src="assets/readme/badge-license.svg" alt="License: MIT" height="27" /></a>
</p>

Give Evaloryx a feature request, README, design doc, diagram, or GitHub URL. It searches across real GitHub repositories, follows the code behind each relevant feature, and proposes **what to reuse, what to adapt, what to build, and where each piece belongs**. Every finding cites exact commit-pinned source lines and keeps `unknown`, `contradicted`, and `proposed` strictly separate.

This repository includes the deployed **FastAPI backend** (`1_backend/`), **React + TypeScript + Tailwind v4 frontend** (`2_frontend/`), **Render Blueprint** (`render.yaml`), shared OpenAPI contract (`1_backend/openapi.json`), worked [source-citations example](examples/source-citations.json), and a 60-project manual QA guide ([test/evaloryx_60_test_projects.md](test/evaloryx_60_test_projects.md)).

*(Free-tier note: Render sleeps the backend after ~15 min idle; first wake-up takes ~30–50s. Check live status at [evaloryx.onrender.com/ready](https://evaloryx.onrender.com/ready).)*

## Quick start

**Terminal 1 — Backend (`http://127.0.0.1:8000`):**
```powershell
cd 1_backend
.\run_backend.ps1        # macOS/Linux: ./run_backend.sh
```

**Terminal 2 — Frontend (`http://localhost:5173`):**
```powershell
cd 2_frontend
npm install
npm run dev
```

*(Optional keys in `1_backend/.env`: add a read-only `GITHUB_TOKEN` for higher rate limits + `/search/code`, and `GEMINI_API_KEY` or `OPENAI_API_KEY` / `LLM_BASE_URL` for grounded AI reasoning via `google-genai` or `openai`-compatible endpoints. The app runs deterministically with zero keys.)*

### Verify locally
```powershell
cd 1_backend
.venv\Scripts\pytest.exe -m "not live" -q   # 51 offline tests; run -m live for Gemini + GitHub checks

cd ..\2_frontend
npm run typecheck
npm run test                                # 8 Vitest unit tests
npm run build
```

## Deployment (Render)

Configured in [render.yaml](render.yaml):
- **Frontend (Static Site, `2_frontend/`):** [https://evaloryx-1.onrender.com/](https://evaloryx-1.onrender.com/) — built with `npm ci && npm run build` (`dist/`), `VITE_API_BASE_URL=https://evaloryx.onrender.com`.
- **Backend (Web Service, `1_backend/`):** [https://evaloryx.onrender.com/](https://evaloryx.onrender.com/) — Python `3.12.7`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/health`, env vars `GITHUB_TOKEN`, `GEMINI_API_KEY`, `LLM_MODEL=gemini-3.1-flash-lite`, `DATABASE_PATH=data/evaloryx.db`, `CORS_ORIGINS`.

## What's built right now

- **3-Layer Low-Token AI "Rocket Fins" (`llm.py`)** — Grounded Gemini/OpenAI reasoning (`gemini-3.1-flash-lite` default with automatic fallback to `gemini-3.5-flash-lite` / `gemini-3-flash-preview`, 12s HTTP timeout, loopback Ollama allowed under `local_only=True`, and redacted errors surfaced in `limitations`).
  1. **Input Fin (`POST /inputs/parse`):** Cleans plain text, Markdown (strips badges, anchor links, and README credit URLs), Mermaid diagrams, React Flow `{ nodes, edges }` JSON, `JobRequest` specs, `package.json`, and GitHub URLs into structured fields.
  2. **Search & File-Picker Fin (`POST /scout` → `POST /jobs`):** Generates context-scoped GitHub + `in:readme` + code-signature queries (filtering `awesome-*` list repos), selects real paths from the repo tree, and runs a **real Adaptive Search 2nd pass** on unresolved required gaps.
  3. **Verification & Synthesis Fin:** Evaluates surgical excerpts with `EvidenceValidator` blocking fabricated source IDs, preserves candidate `summary` + `adaptation_ideas`, and generates a grounded cross-repo **AI Comparison Memo** (`ai_synthesis`).
- **Universal Any-Language Slicing (`universal_slicer.py`) + Multi-Ecosystem Manifests (`manifest.py`)** — Full AST / Tree-sitter parsing for `.py`, `.ts`, `.tsx`, `.mts`, `.js`, `.jsx`, `.mjs`, `.java`, `.go` plus zero-token matching line-window slicing (`text_inspection`) across 30+ extensions (`.cs`, `.rs`, `.c/.cpp/.h/.hpp`, `.kt`, `.swift`, `.rb`, `.php`, `.dart`, `.zig`, `.sh`, etc.) and manifest parsing for `pyproject.toml`, `requirements.txt` (dev/docs separated), `package.json`, `go.mod`, `Cargo.toml`, `*.csproj`, `pom.xml`, `build.gradle(.kts)`, `Gemfile`, `composer.json`, and `pubspec.yaml`.
- **Knowledge Index & Offline Word Search (`GET /index/search`)** — SQLite persists jobs/SSE replay (`Last-Event-ID`), caches findings by `(repo, commit, path, symbol, analysis_version, assumptions)`, and indexes inspected files with **SQLite FTS5**.
- **3-Step Matte Obsidian Glass UI (`2_frontend/`)** — Sticky header stepper (`1 · Start` → `2 · Analyzing` → `3 · Report`), compact `● Live · gemini` status popover, drag-and-drop Composer with one **`Try Demo`** button, glowing **10-Second Decision Summary** (+ **Export `.md` / `.json`**), 5 proof tabs (`Compare & Score`, `Evidence & Code` with inline source chips, `Flow & Swap`, `Risks & Reuse`, and `Code Search`), and a collapsed Audit Trail.

## Worked example · Adding source citations to Evaloryx

> My FastAPI backend already fetches Python files from GitHub. I want users to click a React search result and see the exact function at the commit we inspected. Include async functions. Keep the source local. Prefer the standard library and show decorators when possible.

The team could use Evaloryx to research a feature of Evaloryx itself. The [sample report](examples/source-citations.json) contains fictional repositories and short source excerpts so you can check each decision by hand.

### What deep search uncovers

| Candidate | Finding from the source | Decision |
| --- | --- | --- |
| A · Local Search | The README promises local processing. Following `scan` into `record` reveals a call that posts the file contents to a metrics service. | Reject for violating a required constraint, even though the parser itself is unavailable. |
| B · Import Map | The README covers import graphs. A code search for `AsyncFunctionDef` uncovers `spans`, which also finds the first decorator and the final line of each function. | Reuse the extractor. README-only search could miss it. |
| C · Symbol Scan | Its type check accepts `FunctionDef` alone. | Reject because async functions disappear from the results. |
| E · Quick Outline | Handles both function types but starts at the declaration. | Keep as an alternative if decorator context is unimportant. |

The extractor solves only half the request. Evaloryx searches again for `permalink`, `blob` and GitHub line anchors. It finds **D · Review Links**, a URL builder that encodes paths and accepts a pinned commit. Its range convention differs from B's.

### One line changes the result

Suppose a FastAPI route starts at line 18 and ends at line 23.

```python
@router.get("/jobs/{job_id}")                 # 18
async def get_job(job_id: str):               # 19
    job = await jobs.find(job_id)             # 20
    if job is None:                           # 21
        raise HTTPException(status_code=404)  # 22
    return job                                # 23
```

B reports lines **18 through 23** inclusive. D expects a zero-based range with an exclusive end. Passing `(18, 23)` directly would link to `#L19-L23` and hide the route. Passing `(17, 23)` gives **`#L18-L23`**, preserving the decorator that tells the developer which endpoint this function serves.

### Proposed project plan

| Order | Proposed file | Action | Evidence in the sample |
| --- | --- | --- | --- |
| 1 | `1_backend/analysis/spans.py` | **Reuse** B's extractor after license review. Preserve the path, symbol and line range. | B2, lines 3-7 |
| 2 | `1_backend/citations.py` | **Adapt** the range at D's boundary. Validate the repository, commit, path and lines before forming the link. | B2, lines 6-7 and D1, lines 3-5 |
| 3 | `2_frontend/SourceCitation.tsx` | **Build** a clickable citation beside each finding. Show the excerpt when a link is unavailable. | User requirement R4, uncovered in the inspected set |

For GitHub alone, writing a small formatter that accepts B's original line numbers could be simpler. Reusing D makes more sense if the team already uses its range convention elsewhere.

## How deep the search goes

1. **Understand the project.** Split the request into behaviors, inputs, outputs, required constraints and preferences. Use the user's stack, folders and data flow when provided. Mark inferred choices as assumptions.
2. **Discover implementations.** Search project names, descriptions and READMEs. Independently search modules, files and symbols using aliases, language filters and relevant code patterns. Keep separate implementations within the same repository.
3. **Read the code in context.** Pin a revision and inspect relevant files down to individual tokens. Trace identifiers, types, operators, literals, conditions, loops, return values, imports, configuration and cross-file calls. Follow the values from input to output. Distinguish optional wrappers from required dependencies.
4. **Challenge the match.** Compare claims with reachable code. Use AI reasoning to trace edge cases, explain likely defects and surface useful undocumented functions. Cite the exact lines. Mark unresolved branches and unavailable files.
5. **Search for gaps.** Refine the search for missing helpers, features or compatible alternatives. Record inspected paths, limits and the reason the search stopped. Deep inspection of relevant code does not imply every file in every repository was read.
6. **Produce a project plan.** Rank implementations per requirement, compare combinations, map the proposed changes to files and list remaining work in order. Keep rejected options, assumptions and unresolved risks visible.

## Seven main features

| Capability | What the user gets |
| --- | --- |
| **Multi-Repository Composition** | Select complementary functions for different requirements. Check the boundaries between them before recommending a combination. |
| **Build vs. Reuse Analyzer** | Compare reusing, adapting and writing a small component. Explain the changes, dependencies and likely maintenance effort for each choice. |
| **Integration Simulator** | Trace inputs, outputs, types, formats, errors and data flow on paper. Mark a direct fit, a proposed adapter, a conflict or an unresolved boundary. |
| **Feature Gap Analyzer** | Map each requirement to full, partial, missing or unknown coverage. Show the smallest remaining task or question. |
| **Performance Arena** | Compare algorithms on the same task using theoretical time, auxiliary space, output size and likely bottlenecks. Flag assumptions. |
| **Dependency Risk Analyzer** | Trace required and optional imports, declared versions, conflicts and license evidence. Flag unknowns and any maintenance concerns for review. |
| **Hidden Capability Discovery** | Find useful code omitted from the README. Show the exact symbol, how it can be called and whether it is internal. |

## Five supporting capabilities

| Capability | What the user gets |
| --- | --- |
| **Adaptive Search** | Search again for missing helpers or unmet requirements. Stop when the plan is explained or the search reaches a limit. |
| **Personalized Scoring** | Enforce required constraints first. Apply user weights to supported preferences, explain ties and allow priorities to change. |
| **Architecture Mapping** | Connect each selected function to a target file, its inputs, its consumers and the changes needed at that boundary. |
| **Knowledge Index** | Reuse prior source findings for the same revision and assumptions. Revisit changed files and dependent findings before reusing conclusions. |
| **Evidence Traceability** | Attach each finding to a repository, commit, path, symbol and line range. Distinguish observations, AI inferences and proposed work. |

## Evidence and limits

Evaloryx reads selected files through the GitHub API. **No cloning, repository setup, dependency installation, compilation or execution of candidate code.** The Integration Simulator compares interfaces statically. Performance Arena reports theoretical estimates. Evaloryx proposes changes without editing the user's project.

A finding about a function is `supported`, `contradicted` or `unknown`. Project coverage is `full`, `partial`, `missing` or `unknown`. A missing feature means the inspected options leave a gap. Missing evidence stays unknown. Neither a README claim nor an AI explanation guarantees runtime behavior.

## Two-person division

| Owner | Deliverables |
| --- | --- |
| [Person 1 · Backend](1_backend/README.md) | Query analysis, repository and code search, AI reasoning, the knowledge index, source evidence, compatibility options and the job API. |
| [Person 2 · Frontend](2_frontend/README.md) | Project input, evidence viewer, personalized scoring, coverage and risk comparisons, architecture map and the ordered project plan. |
| Both | Review the [shared example](examples/source-citations.json), check source references and agree on changes to the [API contract](1_backend/README.md#shared-api-contract). |

Person 1 supplies findings and candidate connections. Person 2 uses the [ranking rules](2_frontend/README.md#ranking-rules) to turn those findings into a plan. Changing a preference can change the plan without changing the underlying source evidence.
