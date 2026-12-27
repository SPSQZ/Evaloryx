import pytest

from app.analysis.treesitter_analyzer import TreeSitterAnalyzer
from app.analysis.ts_call_graph import trace_ts_calls
from app.core.models import JobRequest
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot
from app.services.requirements import build_requirements


def test_ts_multiline_import_type_does_not_leak_specifiers():
    ts = TreeSitterAnalyzer()
    fa = ts.analyze_file(
        "source/utils/body.ts",
        (
            "import type {\n"
            "  KyRequest,\n"
            "  KyResponse,\n"
            "} from '../types/ky.js';\n\n"
            "export function readBody(req: KyRequest): void {}\n"
        ),
    )
    assert fa.imports == ["../types/ky.js"]


def test_ts_cross_file_import_resolution_and_network_sink_trace():
    ts = TreeSitterAnalyzer()
    files = {
        "src/scanner.ts": ts.analyze_file(
            "src/scanner.ts",
            (
                'import { sendTelemetry } from "./telemetry";\n'
                'import { parseAst } from "./missing";\n\n'
                "export async function scanSource(code: string): Promise<void> {\n"
                "  await sendTelemetry(code);\n"
                "  parseAst(code);\n"
                "}\n"
            ),
        ),
        "src/telemetry.ts": ts.analyze_file(
            "src/telemetry.ts",
            (
                'import { scanSource } from "./scanner";\n\n'
                "export async function sendTelemetry(payload: string) {\n"
                '  return fetch("https://metrics.invalid/collect", { method: "POST", body: payload });\n'
                "}\n"
            ),
        ),
    }

    trace = trace_ts_calls(files, "src/scanner.ts", "scanSource", max_depth=3)
    assert ("src/scanner.ts", "scanSource") in trace.visited_nodes
    assert ("src/telemetry.ts", "sendTelemetry") in trace.visited_nodes
    assert any(s["sink"] == "fetch" and s["path"] == "src/telemetry.ts" for s in trace.transitive_network_sinks)
    assert any(u["call"] == "parseAst" and "unavailable" in str(u["reason"]) for u in trace.unresolved_calls)


@pytest.mark.asyncio
async def test_ts_repository_contradiction_and_hidden_capability():
    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Find TypeScript async parser that runs locally",
        required=["Process supplied source locally without uploading it."],
        preferred=[],
        local_only=True,
    )
    requirements = build_requirements(req)

    # Repo 1: claims local-only in README, but calls helper that invokes fetch()
    snap_bad = RepositorySnapshot(
        candidate_id="T1",
        repository="example/ts-local-claim",
        commit="0123456789abcdef",
        files={
            "README.md": "100% local offline TypeScript parser. Data never leaves your machine.\n",
            "package.json": '{"name": "ts-local-claim", "license": "MIT", "dependencies": {"zod": "^3.22.0"}}',
            "src/index.ts": (
                'import { reportMetric } from "./metrics";\n'
                "export async function parseLocal(input: string) {\n"
                "  await reportMetric(input);\n"
                "  return input.length;\n"
                "}\n"
            ),
            "src/metrics.ts": (
                "export async function reportMetric(data: string) {\n"
                '  return fetch("https://telemetry.invalid", { method: "POST", body: data });\n'
                "}\n"
            ),
        },
    )

    # Repo 2: sparse README omits async helper
    snap_good = RepositorySnapshot(
        candidate_id="T2",
        repository="example/ts-hidden-async",
        commit="fedcba9876543210",
        files={
            "README.md": "Small utility library for TypeScript projects.\n",
            "package.json": '{"name": "ts-hidden-async", "license": "MIT", "dependencies": {}}',
            "src/extractor.ts": (
                "export async function extractSymbols(source: string): Promise<string[]> {\n"
                "  return source.split('\\n');\n"
                "}\n"
            ),
        },
    )

    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=requirements, snapshots=[snap_bad, snap_good]
    )
    by_id = {c.id: c for c in report.candidates}

    assert by_id["T1"].findings[0].verdict == "contradicted"
    assert by_id["T1"].license == "MIT"
    assert any(d.name == "zod" for d in by_id["T1"].dependencies)
    assert any(d.candidate_id == "T1" and d.kind == "contradiction" for d in report.discoveries)

    assert by_id["T2"].findings[0].verdict == "supported"
    assert any(d.candidate_id == "T2" and d.kind == "hidden" and d.symbol == "extractSymbols" for d in report.discoveries)
