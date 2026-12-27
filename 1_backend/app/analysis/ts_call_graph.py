from __future__ import annotations

import posixpath

from app.analysis.call_graph import CrossFileTrace
from app.analysis.treesitter_analyzer import MultiLangSymbol, TSFileAnalysis, TSImportBinding

_JS_TS_BUILTINS = {
    "fs", "path", "crypto", "url", "http", "https", "stream", "util", "events", "os", "buffer",
    "assert", "querystring", "zlib", "timers",
}

_GLOBAL_JS_BUILTINS = {
    "fetch", "JSON", "Promise", "Math", "Array", "Object", "String", "Number", "Boolean",
    "Date", "RegExp", "Error", "Map", "Set", "console", "setTimeout", "clearTimeout",
    "encodeURIComponent", "decodeURIComponent", "parseInt", "parseFloat",
}

_TS_EXTS = (".ts", ".tsx", ".mts", ".js", ".jsx", ".mjs")


def _resolve_ts_module(
    current_path: str, spec: str, available_paths: set[str]
) -> str | None:
    """Resolve relative TS/JS imports (./foo, ../bar/baz, ./dir/index) across inspected paths."""
    if not spec.startswith("."):
        return None
    cur_dir = posixpath.dirname(current_path)
    base = posixpath.normpath(posixpath.join(cur_dir, spec))
    candidates = [base]
    if not base.endswith(_TS_EXTS):
        for ext in _TS_EXTS:
            candidates.append(f"{base}{ext}")
        for ext in _TS_EXTS:
            candidates.append(posixpath.join(base, f"index{ext}"))
    for cand in candidates:
        if cand in available_paths:
            return cand
    return None


def _build_ts_lookup(files: dict[str, TSFileAnalysis]) -> dict[str, dict[str, MultiLangSymbol]]:
    lookup: dict[str, dict[str, MultiLangSymbol]] = {}
    for path, fa in files.items():
        lookup[path] = {sym.name: sym for sym in fa.symbols}
    return lookup


def _resolve_ts_call(
    caller_path: str,
    call_name: str,
    full_name: str,
    bindings: list[TSImportBinding],
    files: dict[str, TSFileAnalysis],
    symbol_lookup: dict[str, dict[str, MultiLangSymbol]],
) -> tuple[str | None, str | None, str]:
    if call_name in symbol_lookup.get(caller_path, {}):
        return caller_path, call_name, ""

    available = set(files.keys())
    head = full_name.split(".")[0] if full_name else call_name

    for b in bindings:
        if b.local_name == call_name or b.local_name == head:
            target = _resolve_ts_module(caller_path, b.module_specifier, available)
            if target:
                target_sym = call_name if b.imported_name in {None, "*", "default"} else b.imported_name
                if target_sym and target_sym in symbol_lookup.get(target, {}):
                    return target, target_sym, ""
                # Fallback to single/first exported symbol when default-imported
                if b.imported_name == "default" and files[target].symbols:
                    return target, files[target].symbols[0].name, ""
                return target, None, f"Symbol {target_sym!r} not found in {target}"
            mod_root = b.module_specifier.removeprefix("node:").split("/")[0]
            if mod_root in _JS_TS_BUILTINS:
                return None, None, f"Node built-in module ({b.module_specifier})"
            if not b.module_specifier.startswith("."):
                return None, None, f"External package ({b.module_specifier})"
            return None, None, f"Imported module {b.module_specifier!r} unavailable in inspected files"

    return None, None, "Global, builtin, or uninspected symbol"


def trace_ts_calls(
    files: dict[str, TSFileAnalysis],
    entry_path: str,
    entry_symbol: str,
    max_depth: int = 3,
) -> CrossFileTrace:
    """Follow cross-file TS/JS calls from an entry symbol within bounded depth, avoiding cycles."""
    trace = CrossFileTrace(entry_path=entry_path, entry_symbol=entry_symbol)
    symbol_lookup = _build_ts_lookup(files)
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
            target_path, target_sym, reason = _resolve_ts_call(
                cur_path, cs.name, cs.full_name, fa.import_bindings, files, symbol_lookup
            )
            if target_path and target_sym:
                trace.resolved_edges.append((cur_path, cur_sym, target_path, target_sym))
                if (target_path, target_sym) not in visited:
                    queue.append((target_path, target_sym, depth + 1))
            else:
                head = cs.full_name.split(".")[0] if cs.full_name else cs.name
                if cs.name not in _GLOBAL_JS_BUILTINS and head not in _GLOBAL_JS_BUILTINS:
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
