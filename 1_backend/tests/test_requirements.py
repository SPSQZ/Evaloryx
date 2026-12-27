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
