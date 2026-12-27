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


def parse_requirements_txt(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path)
    for raw_line in content.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*(.*)$", line)
        if match:
            pkg = match.group(1).lower()
            spec = match.group(2).strip() or "unpinned"
            info.required_packages[pkg] = spec
    return info


def parse_pyproject_toml(path: str, content: str) -> ManifestInfo:
    info = ManifestInfo(path=path)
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
    info = ManifestInfo(path=path)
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


def parse_manifest(path: str, content: str) -> ManifestInfo:
    name = path.lower().rsplit("/", 1)[-1]
    if name == "requirements.txt":
        return parse_requirements_txt(path, content)
    if name == "pyproject.toml":
        return parse_pyproject_toml(path, content)
    if name == "package.json":
        return parse_package_json(path, content)
    if name.startswith("license"):
        info = ManifestInfo(path=path)
        info.license_name = detect_license_text(content) or "Custom/Unrecognized License"
        return info
    return ManifestInfo(path=path)
