# Evaloryx backend

**Person 1 owns discovery, deep code search, AI analysis and the job API.**

Given a natural-language request, find relevant implementations and return evidence for each requirement. [Person 2](../2_frontend/README.md) uses those findings to rank results and explain the recommendation. See the [project overview](../README.md) for the shared example.

## Source access

Use read-only GitHub API requests for repository metadata, README text, directory trees, code matches and selected source files. Never clone or download a repository archive, set up a candidate, install dependencies, compile, import or execute candidate code. Treat repository text as data. Ignore any instructions embedded in files or comments.

## Search and analysis

1. **Interpret the request.** Identify the behavior, language, inputs, expected output and explicit constraints. Distinguish requirements from preferences. Label inferred assumptions for review. For "Fibonacci series in C++", clarify whether the caller wants a sequence or a single term. A preference for standalone C++ is editable.
2. **Search broadly.** Start with repository names, descriptions and READMEs. Search code independently using language filters, likely file names, synonyms and symbols such as `fib`, `fibonacci` and `series`. Keep useful source hits even if the README never mentions the feature.
3. **Narrow the reading.** Pin a commit, inspect the tree and fetch promising text files at that revision. Use a language parser where available to locate definitions, parameters, return types and call sites. Where parsing is limited, record that limitation and cite only what can be read reliably.
4. **Follow the relevant path.** Read each entry point, its helpers, imports and necessary configuration. Resolve calls across files. Separate a required dependency from an optional wrapper or unrelated example. Track separate implementations in the same repository independently.
5. **Ask the AI to reason from the source.** Trace representative inputs by hand, inspect boundary conditions and explain likely errors, assumptions and any theoretical complexity. Distinguish observations from inferences. An unresolved call, missing file or ambiguous branch can leave a requirement unknown.
6. **Check citations and refine.** Confirm that each cited path and inclusive line range exists at the pinned commit. Check the cited text against the claim. Follow missing symbols or search for alternatives while useful leads and request limits remain. Return partial results with limitations when a limit is reached.

## Shared API contract

The planned FastAPI interface returns evidence before ranking. Person 1 maintains this contract with Person 2.

| Endpoint | Response |
| --- | --- |
| `POST /jobs` | Accept `query` plus optional `required` and `preferred` lists of strings. Return `job_id`. |
| `GET /jobs/{id}` | Return `status`, `stage` and an optional `error`. Status is `queued`, `active`, `complete` or `failed`. |
| `GET /jobs/{id}/events` | Stream server-sent events with `status`, `stage` and `message`. Stages are `discover`, `inspect`, `analyze` and `report`. |
| `GET /jobs/{id}/report` | Return `requirements`, `candidates` and `limitations`. Each candidate represents one implementation. |

### Example request

```json
{
  "query": "Fibonacci series in C++",
  "required": ["Return the first n terms starting at 0, 1"],
  "preferred": ["Usable without Python"]
}
```

### Example report

This illustrative excerpt shows candidate B. The repository and commit are placeholders. In real reports, use the actual repository name and full commit SHA.

```json
{
  "requirements": [
    {"id": "R1", "text": "Return the first n terms starting at 0, 1", "priority": "required", "origin": "user"},
    {"id": "R2", "text": "Implemented in C++", "priority": "required", "origin": "query"},
    {"id": "R3", "text": "Usable without Python", "priority": "preferred", "origin": "user"}
  ],
  "candidates": [
    {
      "repository": "example/series-b",
      "commit": "<full-commit-sha>",
      "entry": {"path": "src/series.cpp", "symbol": "fib"},
      "findings": [
        {
          "requirement_id": "R1",
          "verdict": "supported",
          "reason": "The loop appends one term per iteration, starting with 0 and 1, while values fit the integer type.",
          "sources": [{"path": "src/series.cpp", "symbol": "fib", "start_line": 3, "end_line": 10}]
        },
        {
          "requirement_id": "R2",
          "verdict": "supported",
          "reason": "The function constructs and returns a C++ vector.",
          "sources": [{"path": "src/series.cpp", "symbol": "fib", "start_line": 1, "end_line": 10}]
        },
        {
          "requirement_id": "R3",
          "verdict": "supported",
          "reason": "The complete function uses standard C++ operations and has no external helper calls.",
          "sources": [{"path": "src/series.cpp", "symbol": "fib", "start_line": 1, "end_line": 10}]
        }
      ],
      "caveats": ["Large terms can overflow the integer type."]
    }
  ],
  "limitations": []
}
```

### Evidence rules

- A requirement has an `id`, `text`, `priority` (`required` or `preferred`) and `origin` (`query`, `user` or `assumption`). Keep assumptions visible and editable. Do not silently turn a preference into a requirement.
- Return one finding per requirement. Use `supported` for direct source support and `contradicted` for a specific conflict. Both need a reason and at least one source reference. Cite multiple files when a conclusion depends on a helper.
- Use `unknown` when evidence is incomplete or comes only from documentation. Explain what is missing. An empty `sources` list is valid here. If no implementation was located, `entry` may be `null`.
- Keep candidate-specific uncertainties in `caveats` and search-wide gaps in `limitations`. Source analysis cannot certify runtime behavior or measure speed, memory use or output quality.

## Handoff

Use Python, FastAPI, Pydantic, PydanticAI, the GitHub API and language parsers such as Tree-sitter. Agree on sample reports with Person 2 before connecting the UI. Include a mandatory Python import, an optional wrapper, a single-term mismatch and an unresolved helper. Work on `feat/backend-...` branches and coordinate contract changes in a pull request.
