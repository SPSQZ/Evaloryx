from app.analysis.treesitter_analyzer import TreeSitterAnalyzer


def test_treesitter_parses_typescript_and_javascript():
    ts = TreeSitterAnalyzer()
    assert ts.supports_extension(".ts")
    assert ts.supports_extension(".js")

    ts_code = (
        'import { useState } from "react";\n\n'
        "export async function fetchReport(jobId: string): Promise<Response> {\n"
        "  return fetch(`/jobs/${jobId}/report`);\n"
        "}\n"
    )
    syms, err = ts.analyze("2_frontend/api.ts", ts_code)
    assert err is None
    assert any(s.name == "fetchReport" and s.is_async and s.start_line == 3 and s.end_line == 5 for s in syms)
    assert any("fetch" in s.network_sinks for s in syms)
