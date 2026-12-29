# Evaloryx — 50-Project Manual Testing Guide

A copy-paste reference of **50 real public GitHub repositories** (excluding `SPSQZ/*`) covering every language Evaloryx parses (`.py`, `.ts`, `.tsx`, `.js`, `.jsx`, `.go`, `.java`) plus 4 intentional unsupported-language / docs-only edge cases.

> [!NOTE]
> **Testing without an AI key (`Local analysis only = Checked`):** Deterministic analysis verifies GitHub fetching, AST/Tree-sitter parsing, commit-pinned permalinks, cross-file call tracing, local/network checks, manifests, and dependencies. Broad semantic requirements (e.g., *"retries"*, *"middleware"*, *"JWT expiration"*) are **supposed** to show `unknown` until you add a `GEMINI_API_KEY` or `OPENAI_API_KEY` and uncheck **Local analysis only**.

> [!TIP]
> **GitHub rate limits:** Without `GITHUB_TOKEN` in `1_backend/.env`, GitHub limits unauthenticated REST calls to **60/hour**. Run **1 repo per test** (`Max repos: 1`) or small batches of 2–3 pairs, and set a read-only `GITHUB_TOKEN` before running all 50 in one sitting.

---

## Quick Field Legend (Matches Your Screenshots)

- **Section 1 · Project Brief (Simple mode)**
  - **GitHub repositories:** `owner/repo` from column 2 (one per line)
  - **Query:** Exact prompt to paste
  - **Local analysis only:** Keep **Checked** for deterministic QA (uncheck only when testing with an AI key)
- **Section 1 · Advanced options** *(defaults shown per group unless overridden)*
  - **Max repos:** `1` for single-repo tests (set `2`–`3` when pasting a comparison pair)
  - **Required / Preferred / Stack / Target modules:** Listed concisely in each entry
- **Section 2 · Unified Flow & Plan (Slot #1)**
  - **Role / Scope ID:** `all`, `extract`, `link`, or `view`
  - **Target folder / file path:** Target path where the feature fits in *your* app (e.g., `1_backend/client.py`)
  - **File status label:** `Proposed file` (reusing an external repo into your app) or `Existing file` (if auditing a file in-place)
  - **Component label:** Short human name shown on the card
  - **Pinned repo URL:** Leave **blank** (already entered in `GitHub repositories`)
  - **Required behavior note:** Leave **blank** unless adding an extra slot-only rule

---

## Recommended Multi-Repo Comparison Pairs

Set **Max repos: `2`**, paste both lines into **GitHub repositories**, and reuse the first repo's Query/Slot fields:
- `encode/httpx` + `psf/requests` (async vs. sync Python HTTP)
- `fastapi/fastapi` + `pallets/flask` (async ASGI vs. sync WSGI)
- `davidhalter/parso` + `jedi/jedi` (Python parsing & syntax errors)
- `sindresorhus/ky` + `axios/axios` (TypeScript/JS browser HTTP)
- `expressjs/express` + `fastify/fastify` (Node.js server frameworks)
- `gin-gonic/gin` + `go-chi/chi` (Go HTTP routers)
- `google/gson` + `square/okhttp` (Java library inspection)

---

## Group 1 · Python Web, HTTP & Async (1–10)

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Focus |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `encode/httpx` | Find reusable Python HTTP request handling for a FastAPI service. Inspect async calls, timeouts, error propagation and dependencies. | **Req:** Support asynchronous HTTP requests; Allow request timeout configuration.<br>**Pref:** Prefer fewer required dependencies. | `Python, FastAPI` · `1_backend/` | `all` · `1_backend/client.py` · `Proposed file` · `External API client` | Detects async client, `pyproject.toml` deps, real pinned links. |
| 2 | `psf/requests` | Inspect synchronous Python HTTP session handling, retries, timeouts, and external dependencies for a backend service. | **Req:** Allow configurable request timeout.<br>**Pref:** Prefer minimal dependencies; Prefer simple sync API. | `Python, FastAPI` · `1_backend/` | `all` · `1_backend/http_sync.py` · `Proposed file` · `Sync HTTP client` | Contrasts with `httpx`; shows `urllib3`/`certifi`/`idna`/`charset-normalizer` deps. |
| 3 | `aio-libs/aiohttp` | Inspect async HTTP client/server session management, connection pooling, and exception handling in Python. | **Req:** Support asynchronous HTTP requests.<br>**Pref:** Prefer clear error handling. | `Python, asyncio` · `1_backend/` | `all` · `1_backend/async_http.py` · `Proposed file` · `Async HTTP session` | Checks async symbols, outbound calls, and optional/required deps. |
| 4 | `urllib3/urllib3` | Inspect low-level HTTP connection pooling, retry backoff, and TLS verification behavior. | **Req:** Support configurable retries and timeouts.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/net/` | `all` · `1_backend/net/pool.py` · `Proposed file` · `HTTP connection pool` | Low external dependency footprint; real network calls. |
| 5 | `fastapi/fastapi` | Inspect FastAPI route declaration, dependency injection, OpenAPI generation, and async endpoint support. | **Req:** Support async route handlers.<br>**Pref:** Prefer strong typing via Pydantic. | `Python, FastAPI` · `1_backend/api/` | `all` · `1_backend/api/app.py` · `Proposed file` · `Web API framework` | Checks `starlette`/`pydantic` deps and license metadata. |
| 6 | `pallets/flask` | Inspect Flask routing, request context, error handlers, and WSGI compatibility. | **Req:** Support route registration and error handling.<br>**Pref:** Prefer lightweight core dependencies. | `Python, Flask` · `1_backend/` | `all` · `1_backend/web_app.py` · `Proposed file` · `WSGI microframework` | Checks `werkzeug`/`jinja2`/`click` deps; BSD license. |
| 7 | `encode/starlette` | Inspect ASGI routing, middleware, background tasks, and streaming/SSE responses. | **Req:** Support async ASGI middleware.<br>**Pref:** Prefer minimal dependencies. | `Python, ASGI` · `1_backend/` | `all` · `1_backend/asgi.py` · `Proposed file` · `ASGI toolkit` | Good for checking SSE/streaming & light dep list. |
| 8 | `pallets/werkzeug` | Inspect WSGI HTTP utilities, URL routing rules, request parsing, and security helpers. | **Req:** Process request inputs safely without code execution.<br>**Pref:** Prefer minimal dependencies. | `Python, WSGI` · `1_backend/http/` | `all` · `1_backend/http/utils.py` · `Proposed file` · `WSGI HTTP utilities` | Clean Python modules, clear license/manifest info. |
| 9 | `encode/uvicorn` | Inspect ASGI server startup, lifespan handling, loop setup, and HTTP protocol options. | **Req:** Support async ASGI applications.<br>**Pref:** Prefer optional performance extras. | `Python, ASGI` · `1_backend/` | `all` · `1_backend/server.py` · `Proposed file` · `ASGI server` | Distinguishes required vs. optional dependencies (`uvloop`/`httptools`). |
| 10 | `benoitc/gunicorn` | Inspect WSGI worker process management, timeouts, graceful reload, and configuration loading. | **Req:** Support configurable worker timeouts.<br>**Pref:** Prefer minimal required dependencies. | `Python, WSGI` · `1_backend/` | `all` · `1_backend/gunicorn_cfg.py` · `Proposed file` · `WSGI server` | Good sync process-model contrast vs. `uvicorn`. |

---

## Group 2 · Python Parsing, Validation, Security & CLI (11–20)

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Focus |
| --- | --- | --- | --- | --- | --- | --- |
| 11 | `pallets/itsdangerous` | Inspect cryptographic token signing and verification helpers using only local processing. | **Req:** Process supplied input locally without network uploads.<br>**Pref:** Prefer Python standard library only. | `Python` · `1_backend/security/` | `all` · `1_backend/security/tokens.py` · `Proposed file` · `Token signer` | Clean small repo; stdlib-only local verification. |
| 12 | `pallets/click` | Inspect decorator-based CLI command definitions, option validation, and help text generation. | **Req:** Process CLI arguments locally.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/cli/` | `all` · `1_backend/cli/main.py` · `Proposed file` · `CLI framework` | Good decorator/AST parsing test. |
| 13 | `pydantic/pydantic` | Inspect schema validation, JSON serialization, error reporting, and model typing in Python. | **Req:** Validate structured inputs locally.<br>**Pref:** Prefer clear error details. | `Python, Pydantic` · `1_backend/core/` | `all` · `1_backend/core/models.py` · `Proposed file` · `Schema validator` | Large repo; tests bounded file caps & `pydantic-core`. |
| 14 | `davidhalter/parso` | Find Python source parsing helpers that locate function definitions and report syntax errors without executing code. | **Req:** Locate Python function definitions; Report syntax errors without executing source.<br>**Pref:** Prefer fewer required dependencies. | `Python` · `1_backend/analysis/` | `extract` · `1_backend/analysis/parser.py` · `Proposed file` · `Python parser` | Pure Python parser; `extract` role test; local-only. |
| 15 | `jedi/jedi` | Inspect static Python symbol resolution, cross-file reference lookup, and AST inspection without execution. | **Req:** Process supplied source locally without execution.<br>**Pref:** Prefer minimal required dependencies. | `Python` · `1_backend/analysis/` | `extract` · `1_backend/analysis/symbols.py` · `Proposed file` · `Static analyzer` | Contrasts with `parso`; shows `parso` dependency. |
| 16 | `pylint-dev/astroid` | Inspect Python AST inference, node helpers, import resolution, and exception safety. | **Req:** Analyze Python source statically without executing it.<br>**Pref:** Prefer clean modular exports. | `Python` · `1_backend/analysis/` | `extract` · `1_backend/analysis/ast_infer.py` · `Proposed file` · `AST inference lib` | Tests `extract` role on a real AST toolkit. |
| 17 | `pyca/cryptography` | Inspect high-level encryption (`Fernet`) and key derivation helpers for local secret handling. | **Req:** Process data locally with no outbound uploads.<br>**Pref:** Prefer well-documented APIs. | `Python` · `1_backend/crypto/` | `all` · `1_backend/crypto/cipher.py` · `Proposed file` · `Crypto library` | Mixed Python + Rust repo; checks manifest/license. |
| 18 | `jpadilla/pyjwt` | Inspect JWT encode/decode, signature algorithm validation, and expiration handling. | **Req:** Process tokens locally without remote requests.<br>**Pref:** Prefer minimal required dependencies. | `Python` · `1_backend/auth/` | `all` · `1_backend/auth/jwt.py` · `Proposed file` · `JWT handler` | Small, crisp repo; checks optional `cryptography` extra. |
| 19 | `jd/tenacity` | Inspect configurable retry decorators, exponential backoff strategies, and async retry support. | **Req:** Support async retry handling.<br>**Pref:** Prefer Python standard library only. | `Python` · `1_backend/utils/` | `all` · `1_backend/utils/retry.py` · `Proposed file` · `Retry & backoff` | Clean small stdlib-focused library; async + sync. |
| 20 | `Textualize/rich` | Inspect terminal table, syntax highlighting, markdown rendering, and traceback utilities. | **Req:** Format output locally with no network access.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/ui/` | `all` · `1_backend/ui/console.py` · `Proposed file` · `Terminal formatter` | Checks `markdown-it-py`/`pygments` deps & MIT license. |

---

## Group 3 · Python Utilities, Testing, DB & Scraping (21–28)

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Focus |
| --- | --- | --- | --- | --- | --- | --- |
| 21 | `pytest-dev/pytest` | Inspect fixture injection, assertion rewriting, plugin hooks, and test discovery internals. | **Req:** Discover tests statically from Python modules.<br>**Pref:** Prefer minimal dependencies. | `Python, pytest` · `1_backend/tests/` | `all` · `1_backend/tests/runner.py` · `Proposed file` · `Test framework` | Complex repo; verifies bounded file limits & `pluggy`. |
| 22 | `sqlalchemy/sqlalchemy` | Inspect database engine pooling, session lifecycle, async support, and SQL expression building. | **Req:** Support async database sessions.<br>**Pref:** Prefer optional DB driver extras. | `Python, SQL` · `1_backend/db/` | `all` · `1_backend/db/session.py` · `Proposed file` · `SQL toolkit / ORM` | Very large repo; tests truncation/limits honesty. |
| 23 | `pallets/jinja` | Inspect template parsing, AST compilation, sandboxed environment, and autoescaping controls. | **Req:** Support sandboxed template rendering.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/templates/` | `all` · `1_backend/templates/engine.py` · `Proposed file` · `Template engine` | Clean Python; checks `MarkupSafe` dep & security posture. |
| 24 | `yaml/pyyaml` | Inspect safe YAML loading (`safe_load`) vs. unsafe loading (`load`) and parser error handling. | **Req:** Parse YAML locally without arbitrary code execution.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/config/` | `all` · `1_backend/config/yaml_loader.py` · `Proposed file` · `YAML parser` | Great test for `exec`/safety sinks & `unknown` caveats. |
| 25 | `theskumar/python-dotenv` | Inspect `.env` file parsing, variable interpolation, and override behavior. | **Req:** Read env files locally with no network calls.<br>**Pref:** Prefer Python standard library only. | `Python` · `1_backend/core/` | `all` · `1_backend/core/env.py` · `Proposed file` · `Env file loader` | Tiny clean repo; fast test for stdlib-only detection. |
| 26 | `Delgan/loguru` | Inspect structured logging, log rotation, exception formatting, and async-safe sinks. | **Req:** Support structured local file logging.<br>**Pref:** Prefer minimal required dependencies. | `Python` · `1_backend/core/` | `all` · `1_backend/core/logging.py` · `Proposed file` · `Structured logger` | Checks lightweight deps and MIT license. |
| 27 | `tqdm/tqdm` | Inspect progress bar wrappers, async iteration support, and CLI pipe formatting. | **Req:** Process iterables locally with no network uploads.<br>**Pref:** Prefer Python standard library only. | `Python` · `1_backend/utils/` | `all` · `1_backend/utils/progress.py` · `Proposed file` · `Progress tracker` | Checks stdlib-only + optional extras (`ipywidgets`). |
| 28 | `scrapy/scrapy` | Inspect crawler request scheduling and middleware; verify whether it satisfies a strict local-only constraint. | **Req:** Process supplied input locally without outbound network requests.<br>**Pref:** Prefer minimal dependencies. | `Python` · `1_backend/scraper/` | `all` · `1_backend/scraper/spider.py` · `Proposed file` · `Web crawler` | Intentional **local-only contradiction / network sink** check. |

---

## Group 4 · TypeScript & JavaScript (29–40)

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Focus |
| --- | --- | --- | --- | --- | --- | --- |
| 29 | `sindresorhus/ky` | Find reusable request cancellation and retry handling for a React dashboard using TypeScript fetch wrappers. | **Req:** Support request cancellation.<br>**Pref:** Prefer configurable retries; Prefer zero runtime dependencies. | `React, TypeScript` · `2_frontend/src/` | `all` · `2_frontend/src/api.ts` · `Proposed file` · `Fetch HTTP client` | Clean TS repo; Tree-sitter parsing; near-zero deps. |
| 30 | `axios/axios` | Inspect HTTP request interceptors, timeout handling, cancellation (`AbortController`), and error shaping. | **Req:** Support request cancellation and timeouts.<br>**Pref:** Prefer fewer required dependencies. | `TypeScript, JavaScript` · `2_frontend/src/` | `all` · `2_frontend/src/http.ts` · `Proposed file` · `HTTP client` | Contrasts directly with `ky`; checks `package.json`. |
| 31 | `colinhacks/zod` | Inspect TypeScript runtime schema validation, type inference, and formatted parse errors. | **Req:** Validate structured inputs locally.<br>**Pref:** Prefer zero runtime dependencies. | `TypeScript` · `2_frontend/src/` | `all` · `2_frontend/src/schemas.ts` · `Proposed file` · `TS schema validator` | Zero-dep TS library; clean Tree-sitter symbol output. |
| 32 | `expressjs/express` | Inspect Express middleware chaining, route matching, error handlers, and response helpers. | **Req:** Support middleware and error handling.<br>**Pref:** Prefer minimal required dependencies. | `JavaScript, Node` · `1_backend/` | `all` · `1_backend/express_app.js` · `Proposed file` · `Node web framework` | Classic JS repo; rich `package.json` dependency list. |
| 33 | `fastify/fastify` | Inspect Fastify plugin encapsulation, schema validation, hooks, and async request handling. | **Req:** Support async route handlers.<br>**Pref:** Prefer fewer required dependencies. | `JavaScript, TypeScript, Node` · `1_backend/` | `all` · `1_backend/fastify_app.ts` · `Proposed file` · `Fastify server` | Good contrast vs. `express` in JS/TS. |
| 34 | `pmndrs/zustand` | Inspect lightweight React store creation, selectors, middleware (`persist`), and TypeScript types. | **Req:** Manage client state locally.<br>**Pref:** Prefer minimal external dependencies. | `React, TypeScript` · `2_frontend/src/` | `view` · `2_frontend/src/store.ts` · `Proposed file` · `React state store` | Tests `view` scope + minimal TS deps. |
| 35 | `TanStack/query` | Inspect async query caching, background refetching, retries, and stale-while-revalidate state management. | **Req:** Support async request caching and cancellation.<br>**Pref:** Prefer clean TypeScript types. | `React, TypeScript` · `2_frontend/src/` | `view` · `2_frontend/src/queryClient.ts` · `Proposed file` · `Async cache manager` | Monorepo stress test; checks tree truncation/limits. |
| 36 | `lucide-icons/lucide` | Inspect how React icon components are generated, exported, and tree-shaken in TypeScript. | **Req:** Provide tree-shakeable React components.<br>**Pref:** Prefer zero runtime dependencies. | `React, TypeScript` · `2_frontend/src/` | `view` · `2_frontend/src/icons.tsx` · `Proposed file` · `UI icon library` | Large monorepo edge case (huge file tree). |
| 37 | `lodash/lodash` | Inspect pure JavaScript utility functions (`debounce`, `throttle`, `cloneDeep`) for local processing. | **Req:** Process data locally with zero network calls.<br>**Pref:** Prefer zero runtime dependencies. | `JavaScript` · `2_frontend/src/` | `all` · `2_frontend/src/utils.js` · `Proposed file` · `JS utility toolkit` | Large flat JS module repo; checks Tree-sitter `.js`. |
| 38 | `date-fns/date-fns` | Inspect immutable date parsing, formatting, and timezone helpers in TypeScript. | **Req:** Format dates locally without mutating inputs.<br>**Pref:** Prefer modular tree-shakeable exports. | `TypeScript` · `2_frontend/src/` | `all` · `2_frontend/src/dates.ts` · `Proposed file` · `Date utilities` | Tests large TS utility collection & zero deps. |
| 39 | `markedjs/marked` | Inspect Markdown lexing, token parsing, HTML rendering, and XSS/sanitization notes. | **Req:** Parse Markdown locally without code execution.<br>**Pref:** Prefer minimal dependencies. | `TypeScript, JavaScript` · `2_frontend/src/` | `all` · `2_frontend/src/markdown.ts` · `Proposed file` · `Markdown parser` | Compact TS parser; checks license & zero deps. |
| 40 | `xyflow/xyflow` | Inspect React Flow node/edge graph rendering, custom node handlers, and viewport pan/zoom controls. | **Req:** Render interactive node-edge diagrams in React.<br>**Pref:** Prefer strong TypeScript support. | `React, TypeScript` · `2_frontend/src/` | `view` · `2_frontend/src/FlowMap.tsx` · `Proposed file` · `Node graph canvas` | Directly relevant to Evaloryx's Architecture Map! |

---

## Group 5 · Go & Java (41–46)

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Focus |
| --- | --- | --- | --- | --- | --- | --- |
| 41 | `gin-gonic/gin` | Inspect Go HTTP router registration, middleware chaining, JSON binding, and recovery handling. | **Req:** Support HTTP middleware and error recovery.<br>**Pref:** Prefer minimal external dependencies. | `Go` · `backend/` | `all` · `backend/router.go` · `Proposed file` · `Go HTTP framework` | Tests Tree-sitter `.go` parsing + `go.mod` manifest. |
| 42 | `go-chi/chi` | Inspect lightweight idiomatic Go HTTP routing compatible with `net/http` handlers. | **Req:** Support standard `net/http` middleware.<br>**Pref:** Prefer minimal external dependencies. | `Go` · `backend/` | `all` · `backend/chi_router.go` · `Proposed file` · `Go micro-router` | Contrasts directly with `gin`; zero/minimal deps. |
| 43 | `spf13/cobra` | Inspect Go CLI command trees, flag binding, and subcommand execution structure. | **Req:** Process CLI flags locally.<br>**Pref:** Prefer clear command API. | `Go` · `cmd/` | `all` · `cmd/root.go` · `Proposed file` · `Go CLI library` | Tests `.go` symbols + `go.mod` deps. |
| 44 | `sirupsen/logrus` | Inspect structured Go logging, formatters, hooks, and thread-safe entry emission. | **Req:** Write structured logs locally.<br>**Pref:** Prefer minimal external dependencies. | `Go` · `pkg/log/` | `all` · `pkg/log/logger.go` · `Proposed file` · `Go structured logger` | Small clean Go repo; quick `.go` regression check. |
| 45 | `google/gson` | Inspect Java JSON serialization/deserialization, custom `TypeAdapter` hooks, and null handling. | **Req:** Serialize and parse JSON locally without remote calls.<br>**Pref:** Prefer minimal external dependencies. | `Java` · `src/main/java/` | `all` · `src/main/java/JsonCodec.java` · `Proposed file` · `Java JSON codec` | Tests Tree-sitter `.java` parsing & local-only check. |
| 46 | `square/okhttp` | Inspect Java/Kotlin HTTP client connection pooling, interceptors, timeouts, and retry behavior. | **Req:** Support configurable request timeouts.<br>**Pref:** Prefer clear interceptor API. | `Java` · `src/main/java/` | `all` · `src/main/java/HttpClient.java` · `Proposed file` · `Java HTTP client` | Mixed Java/Kotlin repo; checks `.java` vs. unsupported `.kt` honesty. |

---

## Group 6 · Unsupported-Language & Docs-Only Edge Cases (47–50)

These 4 tests verify that Evaloryx **never crashes or invents findings** when given unsupported languages or zero-code repos:

| # | Repository | Query | Required / Preferred | Stack & Modules | Slot #1 (`Scope` · `Target Path` · `Status` · `Label`) | Expected Honest Behavior |
| --- | --- | --- | --- | --- | --- | --- |
| 47 | `astral-sh/ruff` | Inspect Rust Python linter rules, AST checks, and CLI configuration handling. | **Req:** Parse Python files statically.<br>**Pref:** Prefer fast local execution. | `Rust` · `src/` | `all` · `src/linter.rs` · `Proposed file` · `Rust linter` | Must honestly flag `.rs` as unsupported (or only inspect `.py` helper scripts if present) — no fabricated Rust AST claims. |
| 48 | `JamesNK/Newtonsoft.Json` | Inspect C# JSON serializer settings, custom converters, and error handling. | **Req:** Parse JSON locally with no network calls.<br>**Pref:** Prefer minimal dependencies. | `C#` · `Src/` | `all` · `Src/JsonHelper.cs` · `Proposed file` · `C# JSON library` | Must emit limitation that no supported code files (`.py, .ts, .tsx, .js, .jsx, .java, .go`) were found. |
| 49 | `nlohmann/json` | Inspect header-only C++ JSON parsing, serialization, and exception handling. | **Req:** Parse JSON locally in C++.<br>**Pref:** Prefer header-only minimal dependencies. | `C++` · `include/` | `all` · `include/json.hpp` · `Proposed file` · `C++ JSON parser` | Must honestly report unsupported `.hpp`/`.cpp` instead of inventing findings. |
| 50 | `sindresorhus/awesome` | Find reusable code in this repository to build a local JSON API client. | **Req:** Support local-only processing.<br>**Pref:** Prefer minimal dependencies. | `Markdown` · `docs/` | `all` · `1_backend/client.py` · `Proposed file` · `Docs-only edge case` | Docs/README-only repo — must report no supported code files found and mark requirements `unknown`. |

---

## What to Record While Testing Each Batch
- **Symbol selection sanity:** Did `C1` pick a relevant file/symbol (not an unrelated substring match like `triggerBlink`)?
- **Role accuracy:** Did `scope` stay `all` (or the requested role) instead of switching to `link` or `extract` unexpectedly?
- **Citation accuracy:** Click `C1-S1` — does the commit-pinned GitHub link open the exact highlighted lines?
- **Honesty:** Are unsupported languages, missing licenses, and unproved features shown as `unknown` with clear `limitations`?
- **UI sanity:** Clean wrapping on card paths, no console errors, and `Refresh` keeps active job state (`sessionStorage`).
