"""Inspect resource declarations for a single Skill. No provider or network calls."""
import hashlib
import os
from pathlib import Path
import stat
from urllib.parse import unquote, urlsplit

from .protocol import _LIMIT, _field, _frontmatter, _mapping, _markdown_edges, _read_input, _strings, _text, _yaml_fields
from .resource_scope import parent_fd
from .workspace.common import decode_json

HOSTS = ("codex", "cursor", "dsh", "grok-build")
INPUTS = (*HOSTS, "dsh-definition")


def _resource_status(root, target, *, markdown):
    # Markdown destinations use URI syntax. Paths in YAML are literal filenames.
    if markdown:
        uri = urlsplit(target)
        if uri.scheme or uri.netloc:
            return "external"
        if not uri.path:
            return "document"
        target = unquote(uri.path)
    if root is None:
        return "declared"
    if Path(target).is_absolute() or "\\" in target:
        return "outside-entry"
    try:
        path = (root / target).resolve()
        if not path.is_relative_to(root):
            return "outside-entry"
        if path == root:
            return "directory"
        with parent_fd(root, path.relative_to(root).as_posix()) as (parent, leaf):
            mode = os.stat(leaf, dir_fd=parent, follow_symlinks=False).st_mode
        if stat.S_ISREG(mode):
            return "file"
        return "directory" if stat.S_ISDIR(mode) else "unverified"
    except (FileNotFoundError, NotADirectoryError):
        return "missing"
    except (OSError, RuntimeError, ValueError):
        return "unverified"


def _body_resources(body, offset, filename, root):
    for edge in _markdown_edges(body, offset):
        yield {**edge, "source": filename, "status": _resource_status(
            root, edge["target"], markdown=edge["relation"] == "references")}


def _codex_metadata(root, report):
    import yaml
    from .workspace.dependencies import _open_file

    relative = "agents/openai.yaml"
    try:
        with _open_file(root, Path(relative)) as stream:
            raw = stream.read(_LIMIT + 1)
    except FileNotFoundError:
        if (root / relative).is_symlink():
            raise ValueError("Dangling Codex metadata link")
        return
    except RuntimeError as exc:
        raise ValueError("Cannot resolve Codex metadata") from exc
    if len(raw) > _LIMIT:
        raise ValueError("Codex metadata exceeds 1 MiB")
    try:
        fields = _yaml_fields(yaml.compose(raw, Loader=yaml.BaseLoader))
    except yaml.YAMLError as exc:
        raise ValueError("Malformed agents/openai.yaml") from exc
    report["metadata_source"] = {"file": relative, "sha256": hashlib.sha256(raw).hexdigest()}
    if "interface" in fields:
        interface = _yaml_fields(fields["interface"])
        for key in ("icon_small", "icon_large"):
            if key in interface:
                target = _text(_field(interface, key))
                report["resources"].append({
                    "relation": "ui-asset", "source": relative, "location": "interface." + key,
                    "target": target, "status": _resource_status(root, target, markdown=False),
                })
    if "policy" in fields:
        policy = _yaml_fields(fields["policy"])
        report["invocation"]["model"] = _flag(policy, "allow_implicit_invocation", "codex", True)
    if "dependencies" in fields:
        tools = _yaml_fields(fields["dependencies"]).get("tools")
        if tools is not None:
            if not isinstance(tools, yaml.SequenceNode):
                raise ValueError("dependencies.tools must be a list")
            for index, item in enumerate(tools.value):
                tool = _yaml_fields(item)
                row = {key: _text(_field(tool, key)) for key in ("type", "value")}
                for key in ("transport", "url"):
                    if key in tool:
                        row[key] = _text(_field(tool, key))
                report["tools"].append({**row, "source": relative, "location": f"dependencies.tools[{index}]"})


def _flag(fields, key, host, default):
    if key not in fields:
        return default
    value = _text(_field(fields, key))
    if host == "grok-build" and key == "user-invocable":
        return value == "true"
    choices = {"true": True, "false": False}
    if host == "dsh":
        choices.update(yes=True, on=True, no=False, off=False)
        choices.update({"1": True, "0": False})
    if value.lower() not in choices:
        raise ValueError("Expected a boolean for " + key)
    return choices[value.lower()]


def _local_policy(report, fields, host):
    if host in ("cursor", "grok-build"):
        key = "globs" if host == "cursor" and "paths" not in fields else "paths"
        if key in fields:
            value = _field(fields, key)
            patterns = value.split(",") if host == "cursor" and isinstance(value, str) else _strings(value)
            report["file_scope"] = [_text(p.strip()) for p in patterns]
    if host == "codex":
        return
    if host == "dsh" and fields.keys() & {"modelInvocable", "userInvocable", "disableModelInvocation"}:
        raise ValueError("Unsupported DSH invocation field spelling")
    policy = report["invocation"]
    policy["model"] = not _flag(fields, "disable-model-invocation", host, False)
    if host in ("dsh", "grok-build"):
        policy["user"] = _flag(fields, "user-invocable", host, True)
        if host == "grok-build" and not policy["user"]:
            policy["model"] = False


def inspect_resources(path, kind):
    """Return filesystem observations for a local entry, or declarations for a DSH provider."""
    if kind not in INPUTS:
        raise ValueError("Unknown resource protocol")
    path = Path(path)
    raw = _read_input(path)
    source = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}
    host = "dsh" if kind == "dsh-definition" else kind
    report = {"schema_version": "skills-auditor-skill-resources/v1", "host": host, "source": source,
              "resource_base": {"kind": "directory", "value": "."}, "resources": [], "tools": [],
              "file_scope": [], "invocation": {"model": True, "user": True}}
    if kind == "dsh-definition":
        doc = _mapping(decode_json(raw))
        source["name"] = _text(doc.get("name"))
        base = doc.get("resourceBase")
        report["resource_base"] = {"kind": "unspecified"}
        if base is not None:
            base = _mapping(base)
            key = {"directory": "path", "url": "url", "opaque": "description"}.get(_text(base.get("kind")))
            if not key:
                raise ValueError("Unknown DSH resourceBase kind")
            report["resource_base"] = {"kind": base["kind"], "value": _text(base.get(key))}
        invocation = _mapping(doc.get("invocation"))
        for key in ("model", "user"):
            value = invocation.get(key + "Invocable")
            if type(value) is not bool:
                raise ValueError("Invalid resolved DSH invocation policy")
            report["invocation"][key] = value
        body = doc.get("content")
        if not isinstance(body, str):
            raise ValueError("Expected DSH content")
        report["resources"] = list(_body_resources(body, 0, "content", None))
    else:
        fields, body, offset = _frontmatter(raw.decode("utf-8"))
        root = path.parent.resolve(strict=True)
        source["name"] = _text(_field(fields, "name", root.name if host == "grok-build" else None))
        report["resources"] = list(_body_resources(body, offset, path.name, root))
        _local_policy(report, fields, host)
        if host == "codex":
            _codex_metadata(root, report)
    return report
