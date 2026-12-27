import pytest

from app.citations import (
    build_validated_permalink,
    inclusive_to_half_open,
    permalink_half_open,
)


def test_inclusive_to_half_open_route_decorator_case():
    # Example from PDF page 9: decorator on 18, async def on 19..23
    start, stop = inclusive_to_half_open(18, 23)
    assert (start, stop) == (17, 23)
    url = permalink_half_open("owner/repo", "a1b2c3d4", "1_backend/routes.py", start, stop)
    assert url == "https://github.com/owner/repo/blob/a1b2c3d4/1_backend/routes.py#L18-L23"


def test_one_line_function_conversion():
    assert inclusive_to_half_open(1, 1) == (0, 1)


def test_build_validated_permalink_encodes_spaces_and_rejects_illustrative():
    real = build_validated_permalink(
        repo="owner/repo",
        sha="0123456789abcdef",
        path="src/my module/file name.py",
        first=18,
        last=23,
        total_lines=50,
    )
    assert real == "https://github.com/owner/repo/blob/0123456789abcdef/src/my%20module/file%20name.py#L18-L23"

    # Illustrative commit must NEVER produce a GitHub link
    assert build_validated_permalink("example/import-map", "illustrative-B", "analysis/spans.py", 3, 7) is None
    # Out-of-bounds line range must return None
    assert build_validated_permalink("owner/repo", "0123456789abcdef", "a.py", 1, 99, total_lines=10) is None
    # Invalid range
    with pytest.raises(ValueError):
        inclusive_to_half_open(10, 5)
