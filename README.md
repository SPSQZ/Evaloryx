# Evaloryx

**Deep code search and AI analysis** · Two-person project for the Zyrelyx Global AI Hackathon

Evaloryx helps a developer find the implementation that best fits a request. It starts with ordinary repository search, then reads the relevant files, follows function calls and compares the actual logic. Each recommendation points to the source lines behind it.

**Evaloryx reads source through the GitHub API.** It never clones a candidate repository, sets it up, installs dependencies, builds it or executes its code. AI assessments describe what the inspected source suggests. They cannot guarantee runtime correctness.

## Example search

> Fibonacci series in C++

Suppose the user wants the first `n` terms starting at 0, 1 and prefers a standalone C++ implementation. Show those assumptions so the user can change them. The following candidates are fictional.

| Candidate | What search finds | What the source shows | Recommendation |
| --- | --- | --- | --- |
| A | The README advertises a C++ Fibonacci series. | The C++ function computes the series but always imports a Python module for configuration. | Alternative if Python is acceptable. |
| B | A code search finds `fib` in `src/series.cpp` even though the README omits it. | The function builds the series in a C++ vector using the previous two terms. Its implementation only needs the standard library. | **Best fit** for the stated preference. |
| C | A file contains a function called `nth_fib`. | It returns one number, whereas the request asks for a sequence. | Explain the mismatch and link to the return statement. |

A Python binding elsewhere in a repository says little about the chosen function. Follow the actual call path. If the user explicitly requires pure C++, A becomes ineligible. If both implementations are equally suitable, show the tie.

The same approach applies to other languages and domains. For a voice synthesis request, follow the generation function to see whether it calls a local model or a remote service. Listening quality cannot be inferred from source alone.

## How search works

1. **Understand the query.** Extract the requested behavior, language and explicit constraints. Show inferred interpretations separately from user requirements.
2. **Find candidates.** Search names, descriptions and READMEs, then search source by symbol, synonym and file type. Include relevant code even when documentation is silent.
3. **Read selectively.** Resolve a commit for each repository. Inspect its file tree and fetch relevant files as text. Identify the entry points, definitions and helpers that matter to this request.
4. **Trace the logic.** Use syntax analysis and AI reasoning to inspect branches, return values, dependencies, edge cases and possible bugs. Follow relevant calls across files. Search again for unresolved symbols or missing requirements.
5. **Compare implementations.** Match each finding to a requirement and cite the repository, commit, file, symbol and lines. Show alternatives, gaps and uncertainty alongside the recommendation.

## What counts as evidence

| Finding | Meaning |
| --- | --- |
| `supported` | The inspected source directly supports the requirement under the stated assumptions. |
| `contradicted` | A specific source path conflicts with the requirement. |
| `unknown` | The required evidence is missing, ambiguous or limited to documentation. |

A README is a discovery clue. A missing search hit is inconclusive. When the relevant logic cannot be traced, explain the gap. If no candidate has support for every required item, show the closest matches without declaring a winner.

## Two-person division

| Owner | Responsibility |
| --- | --- |
| [Person 1 · Backend](1_backend/README.md) | Query interpretation, repository and code search, selective source retrieval, AI analysis, citations and the job API. |
| [Person 2 · Frontend](2_frontend/README.md) | Search interface, requirement controls, ranking, comparisons, source viewer and recommendation reports. |
| Both | Agree on the report format, review example queries and check that each recommendation follows from its cited lines. |

Person 1 returns findings for each implementation. Person 2 applies the [ranking rules](2_frontend/README.md#ranking-rules) to those findings. A user can change a preference and see why the order changes.

## Planned interface

The [shared API contract](1_backend/README.md#shared-api-contract) uses `POST /jobs` for a query, `GET /jobs/{id}` for status, `GET /jobs/{id}/events` for live progress and `GET /jobs/{id}/report` for source findings.

- **Backend** uses Python, FastAPI, Pydantic, PydanticAI, the GitHub API and language parsers such as Tree-sitter.
- **Frontend** uses React, TypeScript, Tailwind CSS and server-sent events (SSE).

This project is in the planning stage. The READMEs describe the proposed system.
