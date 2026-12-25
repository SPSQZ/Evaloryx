# Evaloryx frontend

**Person 2 owns the search interface, ranking, comparisons, source viewer and decision reports.**

The interface should answer three questions for each result. Which implementation fits? Which lines support that conclusion? What is still uncertain?

Read the [project overview](../README.md) and use the [shared API contract and example report](../1_backend/README.md#shared-api-contract) from Person 1. All findings come from read-only source analysis. Evaloryx never clones, sets up, builds or executes the repositories it finds.

## Search experience

1. **Query.** Accept a plain-language request in any domain. Let the user specify required behavior and preferences. Display inferred assumptions separately and let the user correct them.
2. **Progress.** Show discovery, file inspection, AI analysis and report preparation. Keep partial results useful and show any limits on the search.
3. **Comparison.** Show a row per implementation, even when two functions come from one repository. Compare the language, expected behavior, required dependencies and findings for each requirement.
4. **Source viewer.** Open the function at its pinned commit, highlight the cited lines and let users follow the relevant helpers. Distinguish README claims, direct code observations and AI interpretations.
5. **Recommendation.** Explain why a result fits, what would change its rank and which caveats matter. Put the relevant source link beside each factual claim.

## Ranking rules

Person 1 supplies a finding for each requirement. Person 2 applies these rules consistently in the comparison and report.

| Evidence for required items | Display | Ranking treatment |
| --- | --- | --- |
| Any `contradicted` | Conflicts with request | Keep visible with the conflicting lines. Exclude from recommendations. |
| No conflicts, but one or more `unknown` | Needs more evidence | Show separately and explain the unresolved item. |
| All `supported` | Matches required items | Rank by the number of supported preferences. |

- Count a preference only when it is `supported`. An `unknown` preference earns no credit and stays visibly distinct from a contradiction. Show ties rather than inventing a difference.
- Treat missing findings as `unknown`. A README mention, repository star count or language tag alone cannot establish a match.
- If no result meets all required items, explain the closest alternatives and gaps. Do not declare a winner.
- Recalculate the order locally when a user changes the priority of an existing requirement. Request fresh analysis for a new or changed behavior.
- Use the label **AI assessment from source**. Never present inferred correctness as a successful test or a complexity estimate as measured performance.

## Worked comparison

> Fibonacci series in C++

The illustrative request requires the first `n` terms starting at 0, 1 and a C++ implementation. The user prefers to avoid Python.

| Finding | A · C++ with Python configuration | B · Standalone C++ | C · Single term |
| --- | --- | --- | --- |
| Returns the series | Supported | Supported | Contradicted |
| Implemented in C++ | Supported | Supported | Supported |
| Usable without Python | Contradicted | Supported | Supported |
| Result | Alternative | **Best fit** | Conflicts with request |

**Example explanation**

B returns a vector of terms using the previous two values. A computes the same sequence but its function always imports a Python configuration module. C returns only one term. Large terms can overflow B's integer type.

If "without Python" becomes required, A moves to the conflict group. If A only has an optional Python wrapper around independent C++ code, do not penalize the C++ entry point. If the relevant helper is inaccessible, show the uncertainty.

## API and state handling

| Endpoint | UI behavior |
| --- | --- |
| `POST /jobs` | Send `query` and optional `required` and `preferred` lists. Save the returned `job_id`. |
| `GET /jobs/{id}` | Restore `status`, `stage` and any `error` on refresh or when the event stream disconnects. |
| `GET /jobs/{id}/events` | Read `status`, `stage` and `message` via EventSource. Show `discover`, `inspect`, `analyze` and `report` in user-friendly language. |
| `GET /jobs/{id}/report` | Render `requirements`, `candidates` and `limitations`. Apply the ranking rules to the findings. |

For each source, use the candidate's `repository` and `commit` with the source's `path`, `start_line` and `end_line` to link to `https://github.com/{repository}/blob/{commit}/{path}#L{start_line}-L{end_line}`. Show `symbol` as the label. When `entry` is null or a source is missing, explain the gap and omit the unavailable link.

## Handoff

Use React, TypeScript, Tailwind CSS and EventSource. Develop with the [illustrative report](../1_backend/README.md#example-report) and clearly marked sample data. Review the three candidates, an unresolved helper and a tie with Person 1. Check that changing a preference affects the recommendation without changing any source evidence. Work on `feat/frontend-...` branches and coordinate contract changes in a pull request.
