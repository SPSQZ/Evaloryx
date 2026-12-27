from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class FunctionSpan:
    """One-based inclusive function span including decorators."""

    name: str
    kind: str
    start_line: int
    end_line: int


def spans(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield (name, first_line, end_line) for regular and async Python functions.

    Reuses the decorator-inclusive span extraction algorithm from the project blueprint:
    counts from 1 and includes both endpoints [first, last].
    """
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            end = node.end_lineno or node.lineno
            yield node.name, first, end


def extract_function_spans(text: str) -> tuple[list[FunctionSpan], str | None]:
    """Extract sorted 1-based inclusive spans; return parse error message if invalid Python."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        return [], f"{type(exc).__name__}: {exc}"

    results: list[FunctionSpan] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            end = node.end_lineno or node.lineno
            results.append(
                FunctionSpan(
                    name=node.name,
                    kind=type(node).__name__,
                    start_line=first,
                    end_line=end,
                )
            )
    results.sort(key=lambda s: (s.start_line, s.end_line, s.name))
    return results, None
