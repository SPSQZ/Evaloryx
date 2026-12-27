from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class TSImportBinding:
    local_name: str
    module_specifier: str
    imported_name: str | None
    line: int


@dataclass
class TSCallSite:
    name: str
    full_name: str
    line: int
    is_awaited: bool = False


@dataclass
class MultiLangSymbol:
    name: str
    kind: str
    language: str
    start_line: int
    end_line: int
    is_async: bool = False
    signature: str = ""
    calls: list[str] = field(default_factory=list)
    call_sites: list[TSCallSite] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    network_sinks: list[str] = field(default_factory=list)
    exec_sinks: list[str] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    return_annotation: str | None = None
    decorators: list[str] = field(default_factory=list)
    is_exported: bool = False
    is_internal: bool = False
    estimated_time: str = "O(1) visible operations (static inspection)."
    estimated_space: str = "O(1) auxiliary space (static inspection)."
    output_size: str = "Single return value or Promise."


@dataclass
class TSFileAnalysis:
    path: str
    language: str
    symbols: list[MultiLangSymbol]
    imports: list[str]
    import_bindings: list[TSImportBinding]
    parse_error: str | None = None


_LANGUAGE_LOADERS = {
    ".ts": ("typescript", "tree_sitter_typescript", "language_typescript"),
    ".tsx": ("tsx", "tree_sitter_typescript", "language_tsx"),
    ".mts": ("typescript", "tree_sitter_typescript", "language_typescript"),
    ".js": ("javascript", "tree_sitter_javascript", "language"),
    ".jsx": ("javascript", "tree_sitter_javascript", "language"),
    ".mjs": ("javascript", "tree_sitter_javascript", "language"),
    ".java": ("java", "tree_sitter_java", "language"),
    ".go": ("go", "tree_sitter_go", "language"),
}

_FUNCTION_NODE_TYPES = {
    "function_declaration",
    "method_definition",
    "method_declaration",
    "arrow_function",
    "function_expression",
}

_CLASS_NODE_TYPES = {
    "class_declaration",
    "interface_declaration",
    "type_declaration",
}

_TS_NETWORK_TOKENS = ("fetch(", "axios.", "http.request", "https.request", "XMLHttpRequest", "ky(")
_TS_EXEC_TOKENS = ("eval(", "new Function(", "child_process", "execSync(", "spawn(")

_IMPORT_FROM_RE = re.compile(
    r"""import\s+(?:type\s+)?(?:(?P<default>[A-Za-z_$][\w$]*)\s*,?\s*)?(?:\*\s+as\s+(?P<ns>[A-Za-z_$][\w$]*))?(?:\{(?P<named>[^}]+)\})?\s*from\s*['"](?P<mod>[^'"]+)['"]"""
)
_REQUIRE_RE = re.compile(
    r"""(?:const|let|var)\s+(?:\{(?P<named>[^}]+)\}|(?P<default>[A-Za-z_$][\w$]*))\s*=\s*require\(\s*['"](?P<mod>[^'"]+)['"]\s*\)"""
)


class TreeSitterAnalyzer:
    """Multi-language static analyzer using Tree-sitter with graceful grammar fallback."""

    def __init__(self) -> None:
        self._parsers: dict[str, tuple[str, object]] = {}
        self.unavailable: dict[str, str] = {}
        self._init_parsers()

    def _init_parsers(self) -> None:
        try:
            from tree_sitter import Language, Parser  # type: ignore
        except Exception as exc:
            for ext in _LANGUAGE_LOADERS:
                self.unavailable[ext] = f"tree-sitter unavailable ({type(exc).__name__})"
            return

        for ext, (lang_name, mod_name, fn_name) in _LANGUAGE_LOADERS.items():
            try:
                mod = __import__(mod_name, fromlist=[fn_name])
                lang_fn = getattr(mod, fn_name)
                language = Language(lang_fn())
                parser = Parser(language)
                self._parsers[ext] = (lang_name, parser)
            except Exception as exc:
                self.unavailable[ext] = f"{lang_name} grammar unavailable ({type(exc).__name__})"

    def supports_extension(self, ext: str) -> bool:
        return ext.lower() in self._parsers

    def supported_extensions(self) -> list[str]:
        return sorted(self._parsers.keys())

    def analyze(self, path: str, source: str) -> tuple[list[MultiLangSymbol], str | None]:
        fa = self.analyze_file(path, source)
        return fa.symbols, fa.parse_error

    def analyze_file(self, path: str, source: str) -> TSFileAnalysis:
        ext = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
        if ext not in self._parsers:
            err = self.unavailable.get(ext, f"Unsupported extension {ext or '(none)'}")
            return TSFileAnalysis(path=path, language="", symbols=[], imports=[], import_bindings=[], parse_error=err)

        lang_name, parser = self._parsers[ext]
        raw_bytes = source.encode("utf-8", errors="replace")
        tree = parser.parse(raw_bytes)
        root = tree.root_node

        imports, bindings = self._extract_imports_and_bindings(root, raw_bytes)
        symbols: list[MultiLangSymbol] = []
        self._walk(root, raw_bytes, lang_name, imports, symbols)
        symbols.sort(key=lambda s: (s.start_line, s.end_line, s.name))
        return TSFileAnalysis(
            path=path,
            language=lang_name,
            symbols=symbols,
            imports=imports,
            import_bindings=bindings,
        )

    @staticmethod
    def _node_text(node, raw_bytes: bytes) -> str:
        return raw_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    def _extract_imports_and_bindings(
        self, root, raw_bytes: bytes
    ) -> tuple[list[str], list[TSImportBinding]]:
        imports: list[str] = []
        bindings: list[TSImportBinding] = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in {"import_statement", "import_declaration"} or (
                node.type in {"lexical_declaration", "variable_declaration"}
                and "require(" in self._node_text(node, raw_bytes)
            ):
                text = self._node_text(node, raw_bytes).strip()
                first_line = text.splitlines()[0][:160] if text else ""
                line_no = node.start_point[0] + 1
                m = _IMPORT_FROM_RE.search(text) or _REQUIRE_RE.search(text)
                if m:
                    mod = m.group("mod")
                    imports.append(mod)
                    gd = m.groupdict()
                    if gd.get("default"):
                        bindings.append(TSImportBinding(gd["default"], mod, "default", line_no))
                    if gd.get("ns"):
                        bindings.append(TSImportBinding(gd["ns"], mod, "*", line_no))
                    if gd.get("named"):
                        for part in gd["named"].split(","):
                            item = part.strip()
                            if not item:
                                continue
                            if " as " in item:
                                orig, alias = [x.strip() for x in item.split(" as ", 1)]
                            else:
                                orig, alias = item, item
                            bindings.append(TSImportBinding(alias, mod, orig, line_no))
                elif first_line:
                    imports.append(first_line)
            stack.extend(reversed(node.children))
        return list(dict.fromkeys(imports)), bindings

    def _walk(
        self,
        root,
        raw_bytes: bytes,
        lang_name: str,
        imports: list[str],
        out: list[MultiLangSymbol],
    ) -> None:
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in _FUNCTION_NODE_TYPES or node.type in _CLASS_NODE_TYPES:
                name_node = node.child_by_field_name("name")
                name = self._node_text(name_node, raw_bytes) if name_node else ""
                if not name and node.type == "arrow_function" and node.parent is not None:
                    var_name = node.parent.child_by_field_name("name")
                    if var_name:
                        name = self._node_text(var_name, raw_bytes)
                if name:
                    text = self._node_text(node, raw_bytes)
                    first_line = text.splitlines()[0].strip()[:140] if text else name
                    start_line = node.start_point[0] + 1
                    end_line = node.end_point[0] + 1
                    is_exported = False
                    decorators: list[str] = []

                    # Walk up export / lexical_declaration / decorator wrappers for accurate range
                    parent = node.parent
                    while parent is not None and parent.type in {
                        "variable_declarator",
                        "lexical_declaration",
                        "variable_declaration",
                        "export_statement",
                        "decorated_definition",
                    }:
                        if parent.type == "export_statement":
                            is_exported = True
                            start_line = min(start_line, parent.start_point[0] + 1)
                        elif parent.type in {"lexical_declaration", "variable_declaration"}:
                            start_line = min(start_line, parent.start_point[0] + 1)
                        parent = parent.parent

                    # Collect preceding sibling decorator nodes (TS/Java)
                    for child in node.children:
                        if child.type == "decorator":
                            decorators.append(self._node_text(child, raw_bytes).strip())

                    is_async = "async " in first_line
                    call_sites, calls = self._collect_calls(node, raw_bytes)
                    net_sinks = [tok.rstrip("(") for tok in _TS_NETWORK_TOKENS if tok in text]
                    exec_sinks = [tok.rstrip("(") for tok in _TS_EXEC_TOKENS if tok in text]
                    params = self._extract_params(node, raw_bytes)
                    ret_ann = self._extract_return_type(node, raw_bytes)
                    loop_count = text.count("for (") + text.count("for(") + text.count("while (")
                    est_time = (
                        f"O(N^{min(loop_count, 2)}) loop operations (static inspection)."
                        if loop_count
                        else "O(1) direct operations (excluding callee cost)."
                    )
                    out.append(
                        MultiLangSymbol(
                            name=name,
                            kind=node.type,
                            language=lang_name,
                            start_line=start_line,
                            end_line=end_line,
                            is_async=is_async,
                            signature=first_line,
                            calls=calls,
                            call_sites=call_sites,
                            imports=imports,
                            network_sinks=net_sinks,
                            exec_sinks=exec_sinks,
                            parameters=params,
                            return_annotation=ret_ann,
                            decorators=decorators,
                            is_exported=is_exported,
                            is_internal=name.startswith("_"),
                            estimated_time=est_time,
                            estimated_space="O(1) to O(N) auxiliary space (static inspection).",
                            output_size="Promise or return value." if is_async else "Single return value.",
                        )
                    )
            stack.extend(reversed(node.children))

    def _extract_params(self, node, raw_bytes: bytes) -> list[str]:
        pnode = node.child_by_field_name("parameters")
        if not pnode:
            return []
        raw = self._node_text(pnode, raw_bytes).strip("()")
        if not raw.strip():
            return []
        return [p.strip().split(":")[0].split("=")[0].strip() for p in raw.split(",") if p.strip()]

    def _extract_return_type(self, node, raw_bytes: bytes) -> str | None:
        rnode = node.child_by_field_name("return_type")
        if not rnode:
            return None
        return self._node_text(rnode, raw_bytes).lstrip(":").strip()[:80]

    def _collect_calls(self, root, raw_bytes: bytes) -> tuple[list[TSCallSite], list[str]]:
        call_sites: list[TSCallSite] = []
        calls: set[str] = set()
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type in {"call_expression", "method_invocation"}:
                fn_node = node.child_by_field_name("function") or node.child_by_field_name("name")
                if fn_node:
                    full_text = self._node_text(fn_node, raw_bytes).strip()
                    short = full_text.split(".")[-1][:60]
                    if short:
                        is_awaited = node.parent is not None and node.parent.type == "await_expression"
                        calls.add(short)
                        call_sites.append(
                            TSCallSite(
                                name=short,
                                full_name=full_text[:100],
                                line=node.start_point[0] + 1,
                                is_awaited=is_awaited,
                            )
                        )
            stack.extend(reversed(node.children))
        return call_sites, sorted(calls)
