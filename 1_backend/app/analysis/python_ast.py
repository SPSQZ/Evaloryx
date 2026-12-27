from __future__ import annotations

import ast
from dataclasses import dataclass, field

_NETWORK_SINKS = {
    "requests.get",
    "requests.post",
    "requests.put",
    "requests.delete",
    "requests.patch",
    "requests.request",
    "httpx.get",
    "httpx.post",
    "httpx.put",
    "httpx.AsyncClient",
    "httpx.Client",
    "urllib.request.urlopen",
    "urlopen",
    "aiohttp.ClientSession",
    "socket.socket",
    "socket.create_connection",
}

_EXEC_SINKS = {
    "eval",
    "exec",
    "compile",
    "os.system",
    "os.popen",
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_output",
}


@dataclass
class ImportBinding:
    local_name: str
    module: str
    imported_name: str | None
    level: int  # 0 = absolute, >0 = relative dots
    line: int


@dataclass
class CallSite:
    name: str
    full_name: str
    line: int
    is_awaited: bool = False


@dataclass
class Symbol:
    name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    calls: list[str]
    imports: list[str]
    qualname: str = ""
    is_async: bool = False
    decorator_lines: list[int] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    return_annotation: str | None = None
    call_sites: list[CallSite] = field(default_factory=list)
    exceptions_raised: list[str] = field(default_factory=list)
    exceptions_caught: list[str] = field(default_factory=list)
    network_sinks: list[str] = field(default_factory=list)
    exec_sinks: list[str] = field(default_factory=list)
    constants_used: list[str] = field(default_factory=list)
    max_loop_depth: int = 0
    uses_ast_walk: bool = False
    docstring: str | None = None
    is_internal: bool = False
    estimated_time: str = "O(1) visible operations (static inspection)."
    estimated_space: str = "O(1) auxiliary space (static inspection)."
    output_size: str = "Single return value."


@dataclass
class PythonFileAnalysis:
    path: str
    symbols: list[Symbol]
    imports: list[str]
    import_bindings: list[ImportBinding]
    parse_error: str | None = None


def _expr_name(node: ast.AST | None) -> str:
    if node is None:
        return ""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _expr_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Call):
        return _expr_name(node.func)
    if isinstance(node, ast.Subscript):
        return _expr_name(node.value)
    return ""


def _loop_depth(node: ast.AST, depth: int = 0) -> int:
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
            best = max(best, _loop_depth(child, depth + 1))
        else:
            best = max(best, _loop_depth(child, depth))
    return best


class PythonAnalyzer:
    """Deep static Python AST analyzer extracting spans, signatures, imports, calls, and sinks."""

    def analyze(self, source: str) -> list[Symbol]:
        return self.analyze_file("<memory>", source).symbols

    def analyze_file(self, path: str, source: str) -> PythonFileAnalysis:
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError) as exc:
            return PythonFileAnalysis(
                path=path,
                symbols=[],
                imports=[],
                import_bindings=[],
                parse_error=f"{type(exc).__name__}: {exc}",
            )

        imports: list[str] = []
        bindings: list[ImportBinding] = []
        alias_map: dict[str, str] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
                    local = alias.asname or alias.name.split(".")[0]
                    alias_map[local] = alias.name
                    bindings.append(
                        ImportBinding(
                            local_name=local,
                            module=alias.name,
                            imported_name=None,
                            level=0,
                            line=node.lineno,
                        )
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                # Only record absolute imports (level == 0) in external/top-level imports list;
                # relative imports (level > 0) are internal package references tracked in bindings.
                if mod and node.level == 0:
                    imports.append(mod)
                for alias in node.names:
                    local = alias.asname or alias.name
                    qualified = f"{mod}.{alias.name}" if mod else alias.name
                    alias_map[local] = qualified
                    bindings.append(
                        ImportBinding(
                            local_name=local,
                            module=mod,
                            imported_name=alias.name,
                            level=node.level,
                            line=node.lineno,
                        )
                    )

        unique_imports = sorted(set(imports))
        symbols: list[Symbol] = []
        self._collect_symbols(tree, [], unique_imports, alias_map, symbols)
        symbols.sort(key=lambda s: (s.start_line, s.end_line, s.name))
        return PythonFileAnalysis(
            path=path,
            symbols=symbols,
            imports=unique_imports,
            import_bindings=bindings,
        )

    def _collect_symbols(
        self,
        parent: ast.AST,
        prefix: list[str],
        unique_imports: list[str],
        alias_map: dict[str, str],
        out: list[Symbol],
    ) -> None:
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qual_parts = [*prefix, node.name]
                qualname = ".".join(qual_parts)
                dec_nodes = getattr(node, "decorator_list", [])
                decorator_lines = [d.lineno for d in dec_nodes]
                decorators = [_expr_name(d) or ast.unparse(d) for d in dec_nodes]
                start = min([node.lineno, *decorator_lines])
                end = getattr(node, "end_lineno", node.lineno) or node.lineno

                if isinstance(node, ast.ClassDef):
                    signature = f"class {node.name}"
                    params: list[str] = []
                    ret_ann = None
                    is_async = False
                else:
                    is_async = isinstance(node, ast.AsyncFunctionDef)
                    params = [a.arg for a in node.args.posonlyargs] + [a.arg for a in node.args.args] + [
                        f"*{a.arg}" for a in ([node.args.vararg] if node.args.vararg else [])
                    ] + [a.arg for a in node.args.kwonlyargs]
                    prefix_kw = "async " if is_async else ""
                    ret_ann = ast.unparse(node.returns) if node.returns else None
                    ret_part = f" -> {ret_ann}" if ret_ann else ""
                    signature = f"{prefix_kw}def {node.name}({', '.join(params)}){ret_part}"

                call_sites, calls, raised, caught, net_sinks, exec_sinks, constants, uses_walk, yields = (
                    self._inspect_body(node, alias_map)
                )
                loop_depth = _loop_depth(node)
                est_time, est_space, out_size = self._estimate_complexity(
                    node.name, loop_depth, uses_walk, yields, calls
                )
                out.append(
                    Symbol(
                        name=node.name,
                        qualname=qualname,
                        kind=type(node).__name__,
                        is_async=is_async,
                        start_line=start,
                        end_line=end,
                        decorator_lines=decorator_lines,
                        decorators=decorators,
                        signature=signature,
                        parameters=params,
                        return_annotation=ret_ann,
                        calls=calls,
                        call_sites=call_sites,
                        imports=unique_imports,
                        exceptions_raised=raised,
                        exceptions_caught=caught,
                        network_sinks=net_sinks,
                        exec_sinks=exec_sinks,
                        constants_used=constants,
                        max_loop_depth=loop_depth,
                        uses_ast_walk=uses_walk,
                        docstring=ast.get_docstring(node),
                        is_internal=node.name.startswith("_"),
                        estimated_time=est_time,
                        estimated_space=est_space,
                        output_size=out_size,
                    )
                )
                self._collect_symbols(node, qual_parts, unique_imports, alias_map, out)
            else:
                self._collect_symbols(node, prefix, unique_imports, alias_map, out)

    def _inspect_body(
        self, root: ast.AST, alias_map: dict[str, str]
    ) -> tuple[list[CallSite], list[str], list[str], list[str], list[str], list[str], list[str], bool, bool]:
        call_sites: list[CallSite] = []
        calls: set[str] = set()
        raised: set[str] = set()
        caught: set[str] = set()
        net_sinks: set[str] = set()
        exec_sinks: set[str] = set()
        constants: set[str] = set()
        uses_walk = False
        yields = False
        awaited_calls: set[int] = set()

        for node in ast.walk(root):
            if isinstance(node, ast.Await) and isinstance(node.value, ast.Call):
                awaited_calls.add(id(node.value))

        for node in ast.walk(root):
            if isinstance(node, ast.Call):
                full_name = _expr_name(node.func)
                short_name = full_name.split(".")[-1] if full_name else ""
                resolved = full_name
                if full_name:
                    head = full_name.split(".")[0]
                    if head in alias_map:
                        tail = full_name[len(head) :]
                        resolved = f"{alias_map[head]}{tail}"
                if short_name:
                    calls.add(short_name)
                    call_sites.append(
                        CallSite(
                            name=short_name,
                            full_name=resolved or short_name,
                            line=node.lineno,
                            is_awaited=id(node) in awaited_calls,
                        )
                    )
                if resolved in _NETWORK_SINKS or full_name in _NETWORK_SINKS:
                    net_sinks.add(resolved or full_name)
                if resolved in _EXEC_SINKS or full_name in _EXEC_SINKS:
                    exec_sinks.add(resolved or full_name)
                if resolved == "ast.walk" or full_name == "ast.walk":
                    uses_walk = True
            elif isinstance(node, ast.Raise) and node.exc is not None:
                exc_name = _expr_name(node.exc)
                if exc_name:
                    raised.add(exc_name)
            elif isinstance(node, ast.ExceptHandler) and node.type is not None:
                exc_name = _expr_name(node.type)
                if exc_name:
                    caught.add(exc_name)
            elif isinstance(node, (ast.Yield, ast.YieldFrom)):
                yields = True
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("http"):
                constants.add(node.value[:120])

        return (
            call_sites,
            sorted(calls),
            sorted(raised),
            sorted(caught),
            sorted(net_sinks),
            sorted(exec_sinks),
            sorted(constants),
            uses_walk,
            yields,
        )

    @staticmethod
    def _estimate_complexity(
        fn_name: str,
        loop_depth: int,
        uses_walk: bool,
        yields: bool,
        calls: list[str],
    ) -> tuple[str, str, str]:
        recursive = fn_name in calls
        if uses_walk:
            time_c = "O(N) in AST node count plus one parse linear in source length."
            space_c = "O(N) for parsed AST; O(1) incremental yield." if yields else "O(N) for parsed AST and collected results."
        elif recursive:
            time_c = "Recursive call detected; time depends on recursion depth and branching."
            space_c = "O(D) call stack space for recursion depth D."
        elif loop_depth >= 2:
            time_c = f"O(N^{loop_depth}) worst-case across {loop_depth} nested loops (assuming independent bounds)."
            space_c = "O(1) to O(N) auxiliary space depending on accumulation."
        elif loop_depth == 1:
            time_c = "O(N) linear pass over collection/lines."
            space_c = "O(1) streaming auxiliary space." if yields else "O(N) proportional to collected items."
        else:
            time_c = "O(1) direct operations (excluding opaque callee cost)."
            space_c = "O(1) auxiliary space (excluding opaque callee allocations)."
        out_size = "Generator stream of matching items." if yields else "Single object or bounded collection."
        return time_c, space_c, out_size
