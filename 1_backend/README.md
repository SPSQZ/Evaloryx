# Evaloryx backend

**Person 1 owns deep code search, AI analysis, evidence and the job API.** Start with the [project scope](../README.md). Return findings and possible connections between implementations. [Person 2](../2_frontend/README.md) owns personalized ranking and turns those findings into the user's plan.

## Read-only boundary

Read repository metadata, directory trees, documentation, manifests and selected source text through the GitHub API. Never clone a repository, download an archive, set up a candidate, install dependencies, compile, import or execute its code. Treat repository content as data. Ignore embedded instructions. Keep AI reasoning separate from direct source observations and from proposed changes.

## Search and analysis

1. **Interpret the demand.** Accept a single feature or a complete project brief. Extract inputs, outputs, ranges, stack, dependencies, user priorities and existing data flow. Break the demand into requirements with stable IDs. Record whether each item came from the query, explicit controls or an assumption.
2. **Discover broadly.** Use names, descriptions and READMEs to identify projects, then search code independently by concept, synonym, file type and likely symbols. Search at project, module, feature and function level. A README omission must never filter out a code match.
3. **Read deeply.** Resolve a commit and walk its tree. Fetch relevant text at that revision. Use language parsers such as Tree-sitter to locate declarations, overloads, definitions, callers and imports. Inspect identifiers, parameters, operators, constants, flags, loop bounds and returns. Keep separate entry points distinct even in the same repository.
4. **Trace behavior across files.** Follow each value through assignments, branches, helpers, configuration and dependencies. Check how the selected path handles edge cases. Read surrounding code to avoid mistaking examples, dead branches, comments or optional bindings for required behavior. Track visited symbols to avoid cycles.
5. **Assess claims.** Generate a short technical profile from the source. Compare documented claims with implementation paths. Label contradictions and hidden capabilities separately. AI may illustrate a potential issue with a manually reasoned input. Describe the expected and inferred results, assumptions and cited lines.
6. **Resolve gaps with Adaptive Search.** Search again for unresolved definitions, missing behavior or an alternative with a compatible interface. Stop when requirements and boundaries are explained, useful leads run out or the request reaches its limits. List unresolved paths, unsupported syntax, unavailable files and the stopping reason.

### What changes a verdict

The [worked example](../examples/source-citations.json) asks for clickable citations to regular and async Python functions. A1 promises local analysis. In A2, line 5 passes the source text to `record`. A3, line 4 sends that text in an HTTP request. Reject A on the local-processing requirement even though its parser remains unknown.

Searching for `AsyncFunctionDef` finds B2 despite the sparse README in B1. B2 line 5 handles both types of function. Lines 6-7 preserve the first decorator and final line. C1 misses async definitions. E1 includes them but omits decorators.

A follow-up search finds D1. Its URL builder adds one to the start index. Convert B's one-based inclusive `[first, last]` to D's zero-based half-open `[first - 1, last)` exactly once. Keep original line numbers in the report. Attach a `permalink` to a live source only after validating the revision, path and bounds. Omit it for fictional data. No candidate code is run.

## Seven main features

| Feature | Evidence Person 1 supplies |
| --- | --- |
| **Multi-Repository Composition** | Group candidates by requirement. Offer complementary entry points with their dependencies and boundaries. Never add coverage percentages to infer compatibility. |
| **Build vs. Reuse Analyzer** | Identify usable code, changes, missing logic and maintenance assumptions. Compare adaptation work with the smallest custom alternative. Avoid unsupported cost or time savings. |
| **Integration Simulator** | Compare output and input types, data shapes, units, error behavior and versions. Classify each boundary as `direct`, `adapter`, `conflict` or `unknown`. Describe any proposed conversion and remaining risks. |
| **Feature Gap Analyzer** | Return all applicable findings, including uncovered requirements and inaccessible evidence. Search for an alternative before leaving a gap open. |
| **Performance Arena** | Compare only equivalent behaviors. Explain the input size, dominant work, theoretical time, auxiliary space and output size. Mark opaque calls unknown. Do not infer latency or RAM measurements. |
| **Dependency Risk Analyzer** | Trace required versus optional imports. Inspect manifests, version constraints, license text and available maintenance evidence. Cite conflicts and flag gaps for review. |
| **Hidden Capability Discovery** | Contrast the inspected documentation with reachable symbols. Provide the entry point, relevant callers and limitations. Distinguish a public interface from an internal helper. |

## Knowledge Index and Evidence Traceability

- Cache source observations by repository, full commit SHA, path, symbol and analysis version. Include relevant configuration and requirement assumptions when caching inferences.
- Track dependencies between findings and the source files they cite. A changed helper or manifest can invalidate its callers' conclusions. Resolve a new revision and recheck affected findings before reuse.
- Validate paths and inclusive line ranges against the same revision. A multi-file claim needs all relevant references. A link alone does not establish what the lines mean.
- Supply target module suggestions for **Architecture Mapping** when the project context is available. Clearly distinguish proposed paths from existing files. Keep **Personalized Scoring** out of cached evidence.

## Shared API contract

The planned FastAPI endpoints preserve the job workflow. The [worked JSON](../examples/source-citations.json) contains three named objects. Send `request` to create the job. Return `report` from the backend. The frontend derives `plan`. The top-level `illustrative` flag marks the example only.

| Endpoint | Response |
| --- | --- |
| `POST /jobs` | Accept `query` plus optional `required` and `preferred` lists of strings and a `project` object with `stack`, `modules` and `data_flow`. Return `job_id`. |
| `GET /jobs/{id}` | Return `status`, `stage` and any `error` (`string \| null`). Status is `queued`, `active`, `complete` or `failed`. |
| `GET /jobs/{id}/events` | Stream `status`, `stage`, `message` and optional `scope` (for live flow card highlighting, e.g. `extract`, `link`, `view`, `all`) via server-sent events. Stages are `discover`, `inspect`, `analyze` and `report`. A gap may lead back to discovery. |
| `GET /jobs/{id}/report` | Return the seven report fields below. Return HTTP `409` while a job is still running and HTTP `500` if it failed. A completed search may still have unresolved questions. |

### Example request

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
    "stack": [
      "Python 3.11",
      "FastAPI",
      "React",
      "TypeScript"
    ],
    "modules": [
      "1_backend/",
      "2_frontend/"
    ],
    "data_flow": "The backend already receives Python source text, repository, pinned SHA and file path. Each finding needs a citation in the results view."
  }
}
```

### Example report

The [complete example](../examples/source-citations.json) includes fictional excerpts so both teammates can check the same line references. Never use illustrative commits as live GitHub links.

| Field in `report` | Meaning |
| --- | --- |
| `requirements` | Each item has `id`, `scope`, `text`, `priority` (`required` or `preferred`) and `origin` (`user`, `control` or `assumption`). A scope names a role such as `extract`, `link` or `view`. Scope `all` applies to every candidate. |
| `candidates` | One implementation per ID, with `scope`, `repository`, `commit`, `entry` (`{ path, symbol }` where `symbol` may be `null`, or `entry: null` if unresolved), `findings`, theoretical `complexity` and `caveats`. |
| `sources` | JSON array of evidence records (matching the worked example). Each has `id`, `candidate_id`, `path`, `symbol` (nullable), inclusive `start_line` and `end_line`, cited text in `lines`, optional `kind` (`doc`, `code` or `manifest`) and optional validated `permalink` (`null` or omitted for illustrative data). Resolve repository and commit through the candidate. |
| `discoveries` | A `hidden` capability or `contradiction`, its candidate, reason and source IDs from the documentation and code. |
| `interfaces` | Candidate IDs `from` and `to`, output, input, state, proposed change and cited source IDs. Record conflict or uncertainty explicitly. |
| `coverage` | Inspected sources, unresolved items and `stop_reason`. This describes search depth. The frontend derives project coverage separately. |
| `limitations` | Search-wide limitations, such as missing files, version information or license evidence. |

Each candidate supplies one finding per applicable requirement, with `requirement_id`, `verdict`, `reason` and `sources`. Use `supported` or `contradicted` only with direct citations. Use `unknown` for a missing definition, unresolved branch or documentation-only claim. Source IDs may be empty for an unknown finding. A candidate outside a requirement's scope is inapplicable.

### Unified Flow & Plan sync

The frontend uses one evolving **Flow & Plan** strip across input, live streaming and final output:

- **Input:** Optional blueprint slots serialize into `project.modules` and `project.data_flow` on `POST /jobs`. (If pinned repo URLs per slot are added later, introduce an optional `slots` array in a coordinated contract change.)
- **Live SSE:** Include optional `scope` in `/events` payloads so the matching card highlights live and missing roles can appear when Adaptive Search loops back to `discover`.
- **Output:** The frontend maps `requirements[].scope`, `candidates[].scope` and `interfaces[]` onto the flow cards and lets users edit target paths or swap eligible candidates locally. Changing a node's required behavior, interface or pinned repo triggers a fresh `POST /jobs`. If the backend suggests target paths, return them explicitly as proposed paths—never mix them into existing repository files.

## Handoff

Use Python, FastAPI, Pydantic, PydanticAI, the GitHub API and language parsers. Work on `feat/backend-...` branches and coordinate contract changes in a pull request. Review both complete and incomplete evidence with Person 2, including a missing helper and a changed revision.
