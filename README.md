# Evaloryx

**Requirement-driven software discovery & evaluation engine**

> Discover what exists. Verify what works. Understand what fits. Identify what still needs to be built.

Evaloryx is an autonomous software research platform built for the **Zyrelyx Global AI Hackathon**. Instead of ranking repositories by stars or README claims, it breaks a project down into testable requirements, discovers candidate repositories and libraries, verifies their capabilities in isolated environments, tests integrations, and produces evidence-backed engineering reports on what to reuse, modify, combine, or build from scratch.

---

## Core Idea

Conventional search treats a **repository** as the unit of search. Evaloryx treats a **requirement** as the unit of search. One repository can satisfy several requirements, and several repositories can be composed to satisfy a single project.

## Workflow

1. **Understand** — Decompose inputs into requirement IDs, acceptance criteria, constraints, and dependencies.
2. **Discover** — Search at project, module, feature, and function levels and shortlist candidates.
3. **Inspect** — Analyze source code, interfaces, dependencies, and undocumented capabilities.
4. **Experiment** — Run generated acceptance tests and benchmarks in isolated sandboxes.
5. **Compare** — Map evidence to requirements, rank candidates, and flag remaining gaps.
6. **Compose** — Find complementary components, build temporary adapters, and test combined behavior.
7. **Report** — Deliver architecture mapping, integration impact, dependency risks, and build-vs-reuse options.

## Key Features

- **Independent Capability Verification** — Generates acceptance tests from requirements and records pass, fail, or unverified results with logs.
- **Build vs. Reuse Analyzer** — Compares building from scratch, adapting one repo, composing repos, or combining libraries with custom modules.
- **Multi-Repository Composition** — Selects and validates complementary candidates rather than naively summing coverage scores.
- **Integration Simulator** — Generates temporary adapters to test schema compatibility and data exchange against the target stack.
- **Feature Gap Analyzer** — Tracks supported, partial, missing, and untested requirements.
- **Performance Arena** — Benchmarks candidates on equivalent workloads (latency, throughput, resource usage).
- **Dependency Risk Analyzer** — Checks versions, vulnerabilities, licenses, maintenance signals, and conflicts.
- **Hidden Capability Discovery** — Surfaces useful functions present in source code but missing from documentation.

## Evidence Model

| Level | Status | Meaning |
| --- | --- | --- |
| `E0` | Claimed | Mentioned in documentation |
| `E1` | Detected | Relevant implementation located in source |
| `E2` | Executed | Functionality ran successfully |
| `E3` | Verified | Independent acceptance tests passed |
| `E4` | Integration verified | Tests passed within the proposed integration environment |

## Planned Tech Stack

- **Frontend:** React, TypeScript, TailwindCSS, React Flow
- **Backend:** Python, FastAPI, PydanticAI, Pydantic (SSE for live progress)
- **Analysis & Testing:** GitHub API, Python AST / Tree-sitter, pytest, psutil, pip-audit
- **Storage & Execution:** PostgreSQL / Supabase, isolated Docker workers
- **LLM:** Configurable provider

## Planned API Surface

- `POST /jobs` — Submit requirements, stack, constraints, and experiment budget
- `GET /jobs/{id}` — Retrieve job status, progress, and errors
- `GET /jobs/{id}/events` — Stream live search and experiment progress (SSE)
- `GET /jobs/{id}/report` — Fetch candidates, requirement mappings, scores, risks, and integration plans

## Status

Early planning / hackathon build. See `software_discovery_evaluation_engine.pdf` in the workspace for the full project blueprint.
