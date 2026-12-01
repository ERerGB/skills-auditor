"""Target-local preflight for explicitly declared SOP dependencies."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat
from typing import NamedTuple, Optional

from ..lifecycle.common import LifecycleError
from .common import decode_json, fail, fields, identifier, relative
from .directory import skill_uuid

MANIFEST = "skills-auditor.dependencies.json"


class SelectedEntry(NamedTuple):
    skill_id: Optional[str]
    package: Path
    entry: str
    source_sha256: str


@contextmanager
def _open_file(root, path, *, project=False):
    from ..resource_scope import parent_fd
    # Package links may refer to siblings inside the reviewed package. Bind
    # project files directly so a project symlink cannot change the binding.
    if not project:
        path = (root / path).resolve().relative_to(root.resolve())
    with parent_fd(root, str(path), nested=project) as (parent, leaf):
        fd = os.open(leaf, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or (project and info.st_nlink != 1):
                raise ValueError("Expected a regular, project-scoped file")
            yield stream


def _readability(root, path, *, project=False):
    try:
        with _open_file(root, path, project=project) as stream:
            stream.read(1)
        return "ready"
    except FileNotFoundError:
        return "missing"
    except (OSError, RuntimeError, ValueError):
        return "unreadable"


def inspect(entries, project, project_files):
    """Inspect each selected SOP once; shared subgraphs and cycles need no recursion.

    entries maps project aliases to (portable UUID, package root, entry, source digest).
    Each selected entry must pass, including every selected transitive dependency.
    """
    by_id = {}
    for entry in entries.values():
        if entry.skill_id:
            if entry.skill_id in by_id:
                fail("workspace_dependencies", "Two selected entries claim the same Skill UUID.", skill_id=entry.skill_id)
            by_id[entry.skill_id] = entry
    rows = []
    for name, (_, root, entry, _) in sorted(entries.items()):
        folder = root / entry
        manifest = folder / MANIFEST
        try:
            manifest.lstat()
        except FileNotFoundError:
            continue
        try:
            with _open_file(root, Path(entry) / MANIFEST) as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("Manifest exceeds 64 KiB")
            value = fields(decode_json(raw), {"schema_version", "dependencies"})
            if value["schema_version"] != "skills-auditor-dependencies/v1" or not isinstance(value["dependencies"], list):
                raise ValueError("Invalid dependencies document")
            for item in value["dependencies"]:
                fields(item, {"step", "required", "kind", "target"})
                if not isinstance(item["step"], str) or not item["step"].strip() or type(item["required"]) is not bool:
                    raise ValueError("Expected a step label and a required boolean")
                kind, target = item["kind"], item["target"]
                row = {"skill": name, **item}
                if kind == "skill":
                    child = by_id.get(skill_uuid(target))
                    row["status"] = "unselected" if child is None else "ready"
                    if child:
                        row.update(source_sha256=child.source_sha256, entry=child.entry,
                                   status=_readability(child.package, Path(child.entry) / "SKILL.md"))
                elif kind in ("file", "project-file"):
                    if kind == "file":
                        base, path = root, Path(entry) / relative(target)
                    else:
                        base, path = project, project_files.get(identifier(target))
                    row["status"] = "unbound" if path is None else _readability(base, path, project=kind == "project-file")
                else:
                    raise ValueError("Unknown dependency kind")
                rows.append(row)
        except (LifecycleError, OSError, RuntimeError, ValueError) as exc:
            fail("workspace_dependencies", "Cannot inspect dependency manifest.", skill=name, reason=str(exc))
    return rows


def blockers(rows):
    return [row for row in rows if row["required"] and row["status"] != "ready"]
