from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field


@dataclass
class ManifestInfo:
    path: str
    required_packages: dict[str, str] = field(default_factory=dict)
    optional_packages: dict[str, str] = field(default_factory=dict)
    license_name: str | None = None
    notes: list[str] = field(default_factory=list)
    is_runtime: bool = True
    kind: str = "generic"  # pyproject | requirements | package_json | license | generic


def parse_requirements_txt(path: str, content: str) -> ManifestInfo:
    lower = path.lower().replace("\\", "/")
    fname = lower.rsplit("/", 1)[-1]
    is_runtime = not (
        any(seg in lower for seg in ("docs/", "/docs/", "tests/", "/tests/", "dev/", "examples/"))
        or any(tag in fname for tag in ("dev", "test", "doc", "lint", "typing"))
    )
    info = ManifestInfo(path=path, is_runtime=is_runtime, kind="requirements")
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", line)
        if match:
            pkg = match.group(1).lower()
            spec = match.group(2).strip() or "unpinned"
            if is_runtime:
                info.required_packages[pkg] = spec
            else:
                info.optional_packages[pkg] = spec
    return info


def parse_pyproject_toml(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="pyproject")
    try:
        data = tomllib.loads(content)
    except Exception as exc:
        info.notes.append(f"Could not parse {path}: {type(exc).__name__}")
        return info

    project = data.get("project", {})
    if isinstance(project.get("license"), dict):
        info.license_name = project["license"].get("text") or project["license"].get("file")
    elif isinstance(project.get("license"), str):
        info.license_name = project["license"]

    for dep in project.get("dependencies", []) or []:
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", str(dep).strip())
        if match:
            info.required_packages[match.group(1).lower()] = match.group(2).strip() or "unpinned"

    opt_groups = project.get("optional-dependencies", {}) or {}
    if isinstance(opt_groups, dict):
        for group_deps in opt_groups.values():
            for dep in group_deps or []:
                match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", str(dep).strip())
                if match:
                    info.optional_packages[match.group(1).lower()] = match.group(2).strip() or "unpinned"
    return info


def parse_package_json(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="package_json")
    try:
        data = json.loads(content)
    except Exception as exc:
        info.notes.append(f"Could not parse {path}: {type(exc).__name__}")
        return info
    if isinstance(data.get("license"), str):
        info.license_name = data["license"]
    for pkg, spec in (data.get("dependencies") or {}).items():
        info.required_packages[pkg.lower()] = str(spec)
    for pkg, spec in (data.get("optionalDependencies") or {}).items():
        info.optional_packages[pkg.lower()] = str(spec)
    return info


def detect_license_text(content: str) -> str | None:
    lowered = content.lower()
    if "mit license" in lowered or "permission is hereby granted, free of charge" in lowered:
        return "MIT"
    if "apache license" in lowered and "version 2.0" in lowered:
        return "Apache-2.0"
    if "gnu general public license" in lowered:
        return "GPL"
    if "bsd 3-clause" in lowered or "redistribution and use in source and binary forms" in lowered:
        return "BSD"
    if "mozilla public license" in lowered:
        return "MPL-2.0"
    return None


def parse_go_mod(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    in_require = False
    for raw in content.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("require ("):
            in_require = True
            continue
        if in_require and line == ")":
            in_require = False
            continue
        if line.startswith("require ") or in_require:
            body = line.removeprefix("require ").strip()
            parts = body.split()
            if len(parts) >= 2:
                pkg = parts[0].lower()
                ver = parts[1]
                if "indirect" in raw:
                    info.optional_packages[pkg] = ver
                else:
                    info.required_packages[pkg] = ver
    return info


def parse_cargo_toml(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    try:
        data = tomllib.loads(content)
    except Exception as exc:
        info.notes.append(f"Could not parse {path}: {type(exc).__name__}")
        return info
    pkg = data.get("package", {}) if isinstance(data.get("package"), dict) else {}
    if isinstance(pkg.get("license"), str):
        info.license_name = pkg["license"]
    for name, spec in (data.get("dependencies") or {}).items():
        ver = spec if isinstance(spec, str) else (spec.get("version") if isinstance(spec, dict) else None)
        info.required_packages[name.lower()] = str(ver or "unpinned")
    for name, spec in (data.get("dev-dependencies") or {}).items():
        ver = spec if isinstance(spec, str) else (spec.get("version") if isinstance(spec, dict) else None)
        info.optional_packages[name.lower()] = str(ver or "unpinned")
    return info


def parse_csproj(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    for m in re.finditer(r'<PackageReference[^>]*Include=["\']([^"\']+)["\'][^>]*>', content, re.IGNORECASE):
        tag = m.group(0)
        pkg = m.group(1).lower()
        vm = re.search(r'Version=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        info.required_packages[pkg] = vm.group(1) if vm else "unpinned"
    return info


def parse_pom_xml(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    for block in re.findall(r"<dependency\b[^>]*>(.*?)</dependency>", content, re.IGNORECASE | re.DOTALL):
        art = re.search(r"<artifactId>\s*([^<\s]+)\s*</artifactId>", block, re.IGNORECASE)
        ver = re.search(r"<version>\s*([^<\s]+)\s*</version>", block, re.IGNORECASE)
        scope = re.search(r"<scope>\s*([^<\s]+)\s*</scope>", block, re.IGNORECASE)
        if art:
            name = art.group(1).lower()
            v = ver.group(1) if ver else "unpinned"
            if scope and scope.group(1).lower() in {"test", "provided"}:
                info.optional_packages[name] = v
            else:
                info.required_packages[name] = v
    return info


def parse_gradle(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    for m in re.finditer(r"(implementation|api|testImplementation)\s*\(?\s*['\"]([^'\"]+)['\"]", content):
        kind_kw, coord = m.group(1), m.group(2)
        parts = coord.split(":")
        name = (parts[1] if len(parts) >= 2 else parts[0]).lower()
        ver = parts[2] if len(parts) >= 3 else "unpinned"
        if kind_kw == "testImplementation":
            info.optional_packages[name] = ver
        else:
            info.required_packages[name] = ver
    return info


def parse_gemfile(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    for m in re.finditer(r"^\s*gem\s+['\"]([^'\"]+)['\"](?:\s*,\s*['\"]([^'\"]+)['\"])?", content, re.MULTILINE):
        info.required_packages[m.group(1).lower()] = m.group(2) or "unpinned"
    return info


def parse_composer_json(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    try:
        data = json.loads(content)
    except Exception:
        return info
    if isinstance(data.get("license"), str):
        info.license_name = data["license"]
    for pkg, spec in (data.get("require") or {}).items():
        if pkg.lower() != "php":
            info.required_packages[pkg.lower()] = str(spec)
    for pkg, spec in (data.get("require-dev") or {}).items():
        info.optional_packages[pkg.lower()] = str(spec)
    return info


def parse_pubspec_yaml(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path, is_runtime=True, kind="generic")
    section: str | None = None
    for raw in content.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith(" "):
            head = raw.strip().rstrip(":")
            section = head if head in {"dependencies", "dev_dependencies"} else None
            continue
        if section and ":" in raw:
            pkg, spec = raw.strip().split(":", 1)
            pkg = pkg.strip().lower()
            spec = spec.strip() or "unpinned"
            if pkg and pkg not in {"sdk", "flutter"}:
                if section == "dependencies":
                    info.required_packages[pkg] = spec
                else:
                    info.optional_packages[pkg] = spec
    return info


def parse_manifest(path: str, content: str) -> ManifestInfo:
    name = path.lower().rsplit("/", 1)[-1]
    if name == "requirements.txt":
        return parse_requirements_txt(path, content)
    if name == "pyproject.toml":
        return parse_pyproject_toml(path, content)
    if name == "package.json":
        return parse_package_json(path, content)
    if name == "go.mod":
        return parse_go_mod(path, content)
    if name == "cargo.toml":
        return parse_cargo_toml(path, content)
    if name.endswith(".csproj"):
        return parse_csproj(path, content)
    if name == "pom.xml":
        return parse_pom_xml(path, content)
    if name in {"build.gradle", "build.gradle.kts"}:
        return parse_gradle(path, content)
    if name == "gemfile":
        return parse_gemfile(path, content)
    if name == "composer.json":
        return parse_composer_json(path, content)
    if name == "pubspec.yaml":
        return parse_pubspec_yaml(path, content)
    if name.startswith("license"):
        info = ManifestInfo(path=path, is_runtime=False, kind="license")
        info.license_name = detect_license_text(content) or "Custom/Unrecognized License"
        return info
    return ManifestInfo(path=path)
