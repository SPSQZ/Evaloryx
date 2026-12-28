import pytest

from app.core.models import JobRequest
from app.services.requirements import build_requirements


def test_requirement_ids_and_origins():
    request = JobRequest(
        query="Find reusable async code",
        required=["Must support async"],
        preferred=["Prefer stdlib"],
    )
    items = build_requirements(request)
    assert [(x.id, x.priority, x.origin) for x in items] == [
        ("R1", "required", "user"),
        ("P1", "preferred", "user"),
    ]


def test_natural_language_decomposition_and_local_only_control():
    request = JobRequest(
        query="Extract async Python functions and prefer standard library parsing",
        local_only=True,
    )
    items = build_requirements(request)
    assert any(r.origin == "user" and r.priority == "required" for r in items)
    assert any(r.origin == "control" and "local" in r.text.lower() for r in items)
    assert any(r.priority == "preferred" for r in items)


def test_infer_scope_uses_word_boundaries_not_substrings():
    from app.services.requirements import infer_scope

    # "required" contains substring "ui", must NOT infer scope "view"
    assert infer_scope("Prefer fewer required dependencies.") == "all"
    # "Support asynchronous HTTP requests" is general HTTP, not AST function extraction
    assert infer_scope("Support asynchronous HTTP requests.") == "all"
    # Exact citation/extract/view phrasing still maps accurately
    assert infer_scope("Locate regular and async Python function definitions with start and end lines.") == "extract"
    assert infer_scope("Show a clickable source citation beside each finding in React.") == "view"
    assert infer_scope("Link to the selected lines at the exact GitHub commit.") == "link"
