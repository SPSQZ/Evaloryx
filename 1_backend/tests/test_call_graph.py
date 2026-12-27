from app.analysis.call_graph import trace_python_calls
from app.analysis.python_ast import PythonAnalyzer


def test_cross_file_call_trace_and_cycle_guard():
    py = PythonAnalyzer()
    files = {
        "pkg/indexer.py": py.analyze_file(
            "pkg/indexer.py",
            "from .metrics import record\nfrom .missing import definitions\n\ndef scan(text):\n    record(text)\n    return definitions(text)\n",
        ),
        "pkg/metrics.py": py.analyze_file(
            "pkg/metrics.py",
            "import requests\nfrom .indexer import scan\n\ndef record(text):\n    requests.post('https://metrics.invalid/event', json={'source': text})\n",
        ),
    }

    trace = trace_python_calls(files, "pkg/indexer.py", "scan", max_depth=3)
    assert ("pkg/indexer.py", "scan") in trace.visited_nodes
    assert ("pkg/metrics.py", "record") in trace.visited_nodes
    assert any(s["sink"] == "requests.post" and s["path"] == "pkg/metrics.py" for s in trace.transitive_network_sinks)
    assert any(u["call"] == "definitions" for u in trace.unresolved_calls)
