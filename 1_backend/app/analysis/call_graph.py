from __future__ import annotations

import sys
from dataclasses import dataclass, field

from app.analysis.python_ast import ImportBinding, PythonFileAnalysis, Symbol

_STDLIB = sys.stdlib_module_names


@dataclass
class CrossFileTrace:
    entry_path: str
    entry_symbol: str
    visited_nodes: list[tuple[str, str]] = field(default_factory=list)
    resolved_edges: list[tuple[str, str, str, str]] = field(default_factory=list)  # (from_path, from_sym, to_path, to_sym)
    unresolved_calls: list[dict[str, str | int]] = field(default_factory=list)
    transitive_network_sinks: list[dict[str, str | int]] = field(default_factory=list)
    transitive_exec_sinks: list[dict[str, str | int]] = field(default_factory=list)
    helper_paths: list[str] = field(default_factory=list)


def _resolve_module_to_path(
    current_path: str, module: str, level: int, available_paths: set[str]
) -> str | None:
    """Resolve a Python module/relative import against the set of inspected repository paths."""
    if level > 0:
        parts = current_path.split("/")[:-1]  # directory of current file
        up = level - 1
        if up > len(parts):
            return None
        base_parts = parts[: len(parts) - up] if up > 0 else parts
        rel_parts = [p for p in module.split(".") if p] if module else []
        target_parts = [*base_parts, *rel_parts]
    else:
        target_parts = [p for p in module.split(".") if p]

    if not target_parts:
        return None
    joined = "/".join(target_parts)
    candidates = [f"{joined}.py", f"{joined}/__init__.py"]
    for cand in candidates:
        if cand in available_paths:
            return cand
    # Also match common src/ prefixes in repository trees
    for prefix in ("src/", "app/", "1_backend/"):
        for cand in candidates:
            if f"{prefix}{cand}" in available_paths:
                return f"{prefix}{cand}"
    return None


def _build_symbol_lookup(
    files: dict[str, PythonFileAnalysis]
) -> dict[str, dict[str, Symbol]]:
    lookup: dict[str, dict[str, Symbol]] = {}
    for path, fa in files.items():
        by_name: dict[str, Symbol] = {}
        for sym in fa.symbols:
            by_name.setdefault(sym.name, sym)
            if sym.qualname:
                by_name.setdefault(sym.qualname, sym)
        lookup[path] = by_name
    return lookup


def _resolve_call_target(
    caller_path: str,
    call_name: str,
    full_name: str,
    bindings: list[ImportBinding],
    files: dict[str, PythonFileAnalysis],
    symbol_lookup: dict[str, dict[str, Symbol]],
) -> tuple[str | None, str | None, str]:
    """Return (target_path, target_symbol, reason_if_unresolved)."""
    # 1. Same-file definition
    if call_name in symbol_lookup.get(caller_path, {}):
        return caller_path, call_name, ""

    available = set(files.keys())
    head = full_name.split(".")[0] if full_name else call_name

    # 2. Match explicit import bindings
    for b in bindings:
        if b.local_name == call_name or b.local_name == head:
            target_file = _resolve_module_to_path(caller_path, b.module, b.level, available)
            if target_file:
                target_sym = b.imported_name or call_name
                if target_sym in symbol_lookup.get(target_file, {}):
                    return target_file, target_sym, ""
                return target_file, None, f"Symbol {target_sym!r} not found in {target_file}"
            # Check if from . import X where X is submodule
            if b.imported_name:
                sub_mod = f"{b.module}.{b.imported_name}" if b.module else b.imported_name
                sub_file = _resolve_module_to_path(caller_path, sub_mod, b.level, available)
                if sub_file and call_name in symbol_lookup.get(sub_file, {}):
                    return sub_file, call_name, ""
            if b.level == 0 and b.module.split(".")[0] in _STDLIB:
                return None, None, f"Python standard library call ({b.module})"
            return None, None, f"Imported module {b.module or b.local_name!r} unavailable in inspected files"

    return None, None, "External, builtin, or uninspected symbol"


def trace_python_calls(
    files: dict[str, PythonFileAnalysis],
    entry_path: str,
    entry_symbol: str,
    max_depth: int = 3,
) -> CrossFileTrace:
    """Follow cross-file calls from an entry symbol within bounded depth, avoiding cycles."""
    trace = CrossFileTrace(entry_path=entry_path, entry_symbol=entry_symbol)
    symbol_lookup = _build_symbol_lookup(files)
    visited: set[tuple[str, str]] = set()
    queue: list[tuple[str, str, int]] = [(entry_path, entry_symbol, 0)]

    while queue:
        cur_path, cur_sym, depth = queue.pop(0)
        key = (cur_path, cur_sym)
        if key in visited:
            continue
        visited.add(key)
        trace.visited_nodes.append(key)
        if cur_path != entry_path and cur_path not in trace.helper_paths:
            trace.helper_paths.append(cur_path)

        fa = files.get(cur_path)
        sym_obj = symbol_lookup.get(cur_path, {}).get(cur_sym)
        if not fa or not sym_obj:
            continue

        for sink in sym_obj.network_sinks:
            trace.transitive_network_sinks.append(
                {"path": cur_path, "symbol": cur_sym, "sink": sink, "line": sym_obj.start_line}
            )
        for sink in sym_obj.exec_sinks:
            trace.transitive_exec_sinks.append(
                {"path": cur_path, "symbol": cur_sym, "sink": sink, "line": sym_obj.start_line}
            )

        if depth >= max_depth:
            continue

        for cs in sym_obj.call_sites:
            target_path, target_sym, reason = _resolve_call_target(
                cur_path, cs.name, cs.full_name, fa.import_bindings, files, symbol_lookup
            )
            if target_path and target_sym:
                trace.resolved_edges.append((cur_path, cur_sym, target_path, target_sym))
                if (target_path, target_sym) not in visited:
                    queue.append((target_path, target_sym, depth + 1))
            else:
                # Filter noisy Python builtins like len/min/max/isinstance/print
                if cs.name not in {
                    "len", "min", "max", "sum", "sorted", "set", "list", "dict", "tuple",
                    "str", "int", "float", "bool", "isinstance", "getattr", "hasattr",
                    "enumerate", "zip", "range", "print", "ValueError", "TypeError",
                }:
                    trace.unresolved_calls.append(
                        {
                            "caller_path": cur_path,
                            "caller_symbol": cur_sym,
                            "call": cs.name,
                            "full_call": cs.full_name or cs.name,
                            "line": cs.line,
                            "reason": reason,
                        }
                    )

    return trace
