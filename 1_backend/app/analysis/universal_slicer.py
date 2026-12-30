from __future__ import annotations

import re
from dataclasses import dataclass

# Broad set of source code extensions across major ecosystems for universal
# zero-token retrieval & line-window inspection (even without a Tree-sitter grammar).
EXT_LANGUAGE_MAP: dict[str, str] = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".java": "Java",
    ".go": "Go",
    ".cs": "C#",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C/C++",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".swift": "Swift",
    ".rb": "Ruby",
    ".php": "PHP",
    ".scala": "Scala",
    ".dart": "Dart",
    ".zig": "Zig",
    ".lua": "Lua",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".sh": "Shell",
    ".bash": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".r": "R",
    ".m": "Objective-C",
    ".mm": "Objective-C++",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".xaml": "XAML",
    ".proto": "Protobuf",
    ".graphql": "GraphQL",
    ".tf": "Terraform",
}

UNIVERSAL_CODE_EXTS: tuple[str, ...] = tuple(EXT_LANGUAGE_MAP.keys())

MANIFEST_FILENAMES: set[str] = {
    "readme.md",
    "readme",
    "pyproject.toml",
    "requirements.txt",
    "package.json",
    "go.mod",
    "cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "gemfile",
    "composer.json",
    "pubspec.yaml",
    "license",
    "license.md",
}

_DECL_PATTERNS = re.compile(
    r"^\s*(?:pub(?:lic)?|priv(?:ate)?|prot(?:ected)?|internal|static|async|export|override|virtual|suspend|inline|fn|func|def|class|struct|interface|trait|enum|impl|module|function)\b"
    r".{0,80}?([A-Za-z_][A-Za-z0-9_]*)\s*(?:[\(\{:<]|$)"
)


def is_manifest_path(path: str) -> bool:
    name = path.lower().rsplit("/", 1)[-1]
    return name in MANIFEST_FILENAMES or name.endswith(".csproj") or name.endswith(".sln")


def is_universal_code_path(path: str, extra_exts: set[str] | None = None) -> bool:
    lower = path.lower()
    if any(lower.endswith(ext) for ext in UNIVERSAL_CODE_EXTS):
        return True
    if extra_exts and any(lower.endswith(ext) for ext in extra_exts):
        return True
    return False


def detect_language_from_path(path: str) -> str | None:
    lower = path.lower()
    if "." not in lower:
        return None
    ext = "." + lower.rsplit(".", 1)[-1]
    return EXT_LANGUAGE_MAP.get(ext)


@dataclass
class CodeWindow:
    start_line: int
    end_line: int
    symbol_hint: str | None
    score: int


def slice_relevant_windows(
    content: str,
    terms: list[str],
    *,
    max_windows: int = 3,
    context_before: int = 4,
    context_after: int = 24,
) -> list[CodeWindow]:
    """Zero-token line-window slicer for ANY language without requiring an AST grammar.

    Returns 1-based inclusive windows around the highest-scoring matches so the LLM
    only inspects surgical excerpts and EvidenceValidator can verify exact lines.
    """
    lines = content.splitlines()
    if not lines:
        return []

    clean_terms = list(dict.fromkeys(t.lower() for t in terms if len(t) >= 3))
    hits: list[tuple[int, int, str | None]] = []  # (score, line_idx_0, symbol_hint)

    for idx, line in enumerate(lines):
        low = line.lower()
        score = sum(3 for t in clean_terms if t in low)
        m = _DECL_PATTERNS.match(line)
        sym_hint = m.group(1) if m else None
        if sym_hint:
            score += 2
            if any(t in sym_hint.lower() for t in clean_terms):
                score += 4
        if score >= 3:
            hits.append((score, idx, sym_hint))

    if not hits:
        # Fallback: first non-empty window (up to 35 lines) so citations remain valid.
        return [CodeWindow(start_line=1, end_line=min(35, len(lines)), symbol_hint=None, score=1)]

    hits.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[CodeWindow] = []
    for score, idx, sym_hint in hits:
        start = max(1, idx + 1 - context_before)
        end = min(len(lines), idx + 1 + context_after)
        # Merge or skip heavily overlapping windows
        merged = False
        for existing in chosen:
            if not (end < existing.start_line - 2 or start > existing.end_line + 2):
                existing.start_line = min(existing.start_line, start)
                existing.end_line = max(existing.end_line, end)
                existing.score = max(existing.score, score)
                if not existing.symbol_hint and sym_hint:
                    existing.symbol_hint = sym_hint
                merged = True
                break
        if not merged:
            chosen.append(CodeWindow(start_line=start, end_line=end, symbol_hint=sym_hint, score=score))
        if len(chosen) >= max_windows:
            break

    chosen.sort(key=lambda w: w.start_line)
    return chosen
