"""Read-only inventory of skill names in a single host project."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Iterable

from skills_auditor.cli import _IGNORE_SKILL_SCAN_SEGMENTS, parse_skill_name
from skills_auditor.environments import BUILTIN_ENVIRONMENTS


def inventory(roots: Iterable[Path]) -> dict:
    names: dict[str, dict[Path, Path]] = {}
    errors = []
    scanned = []

    def record(error: OSError) -> None:
        errors.append(str(error))

    def add(manual: Path) -> None:
        try:
            physical = manual.resolve(strict=True)
            name = parse_skill_name(manual, require_declared=True)
        except (OSError, RuntimeError, ValueError) as error:
            errors.append(f"{manual}: {error}")
            return
        names.setdefault(name, {}).setdefault(physical, manual)

    for root in roots:
        try:
            entries = sorted(root.iterdir())
        except FileNotFoundError as error:
            if root.is_symlink():
                record(error)
            continue
        except OSError as error:
            record(error)
            continue
        scanned.append(str(root))
        for entry in entries:
            if entry.name == "SKILL.md":
                add(entry)
                continue
            if entry.name.startswith(".") or entry.name in _IGNORE_SKILL_SCAN_SEGMENTS:
                continue
            try:
                is_directory = stat.S_ISDIR(entry.stat().st_mode)
            except OSError as error:
                record(error)
                continue
            if not is_directory:
                continue
            for directory, dirs, files in os.walk(entry, onerror=record):
                dirs[:] = sorted(d for d in dirs if d not in _IGNORE_SKILL_SCAN_SEGMENTS)
                if "SKILL.md" in files:
                    add(Path(directory) / "SKILL.md")

    return {
        "scanned_roots": scanned,
        "skill_count": sum(map(len, names.values())),
        "duplicates": {name: sorted(map(str, paths.values())) for name, paths in sorted(names.items()) if len(paths) > 1},
        "errors": errors,
    }


def project_audit(project: Path, host: str) -> dict:
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise ValueError(f"Project is not a directory: {project}")
    roots = BUILTIN_ENVIRONMENTS.get(host).project_roots(project)
    return {"project": str(project), "host": host, **inventory(roots)}
