from app.analysis.python_ast import PythonAnalyzer
from app.analysis.spans import extract_function_spans, spans


def test_finds_sync_async_and_decorator_lines():
    source = (
        '@router.get("/x")\n'
        "def sync(x):\n"
        "    return helper(x)\n\n"
        '@router.post("/y")\n'
        "async def async_fn(y):\n"
        "    return await other(y)\n"
    )
    symbols = PythonAnalyzer().analyze(source)
    assert [(s.name, s.start_line, s.end_line) for s in symbols] == [
        ("sync", 1, 3),
        ("async_fn", 5, 7),
    ]
    assert "helper" in symbols[0].calls
    assert "other" in symbols[1].calls
    assert symbols[1].is_async is True


def test_nested_definitions_and_multiple_decorators():
    source = (
        "class Service:\n"
        "    @dec1\n"
        "    @dec2\n"
        "    async def fetch(self, item_id: str) -> dict:\n"
        "        def inner(v):\n"
        "            return v\n"
        "        return inner(item_id)\n"
    )
    symbols = PythonAnalyzer().analyze(source)
    by_qual = {s.qualname: s for s in symbols}
    assert "Service" in by_qual
    assert "Service.fetch" in by_qual
    assert "Service.fetch.inner" in by_qual
    assert by_qual["Service.fetch"].start_line == 2
    assert by_qual["Service.fetch"].end_line == 7
    assert by_qual["Service.fetch"].return_annotation == "dict"


def test_spans_helper_and_syntax_error():
    source = '@app.get("/jobs/{job_id}")\nasync def get_job(job_id: str):\n    return job_id\n'
    assert list(spans(source)) == [("get_job", 1, 3)]
    parsed, err = extract_function_spans("def broken(:\n")
    assert parsed == []
    assert err is not None and "SyntaxError" in err
