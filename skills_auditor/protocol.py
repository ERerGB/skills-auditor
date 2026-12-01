"""Read-only evidence about relationships declared by Skill and host documents."""

import hashlib
import os
from pathlib import Path
import re
import stat

from .workspace.common import decode_json

SOURCE_KINDS = ("skill", "claude-skill", "claude-agent", "claude-plugin", "claude-request", "claude-hook")
_LIMIT = 1024 * 1024


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty text value")
    return value


def _strings(value):
    if isinstance(value, list):
        return [_text(item) for item in value]
    return [_text(value)]


def _mapping(value):
    if not isinstance(value, dict):
        raise ValueError("Expected a mapping")
    return value


def _frontmatter(text):
    import yaml

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip() != "---":
        raise ValueError("Missing opening frontmatter delimiter")
    end = next((n for n in range(1, len(lines)) if lines[n].rstrip() == "---"), None)
    if end is None:
        raise ValueError("Missing closing frontmatter delimiter")
    # BaseLoader preserves literal identifiers (including YAML words like 'on').
    # Inspect only the top-level fields we consume, without constructing YAML objects.
    try:
        node = yaml.compose("".join(lines[1:end]), Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError) as exc:
        raise ValueError("Malformed YAML frontmatter") from exc
    return _yaml_fields(node), "".join(lines[end + 1:]), end + 1


def _yaml_fields(node):
    import yaml

    if not isinstance(node, yaml.MappingNode):
        raise ValueError("Expected a YAML mapping")
    fields = {}
    for key, value in node.value:
        if not isinstance(key, yaml.ScalarNode) or key.value in fields:
            raise ValueError("Expected distinct scalar YAML keys")
        fields[key.value] = value
    return fields


def _field(fields, key, default=None):
    import yaml

    node = fields.get(key)
    if node is None:
        return default
    if isinstance(node, yaml.ScalarNode):
        return _text(node.value)
    if isinstance(node, yaml.SequenceNode) and all(isinstance(v, yaml.ScalarNode) for v in node.value):
        return [_text(v.value) for v in node.value]
    raise ValueError("Unsupported value for " + key)


def _edge(relation, target, location, **details):
    return {"relation": relation, "target": _text(target), "location": location, **details}


def _markdown_edges(body, offset):
    # Block source maps retain the containing paragraph even for reference-style
    # links and links spanning lines. CommonMark leaves code examples opaque.
    from markdown_it import MarkdownIt

    for block in MarkdownIt("commonmark").parse(body):
        if block.type != "inline":
            continue
        location = "lines:{}-{}".format(offset + block.map[0] + 1, offset + block.map[1])
        for token in block.children:
            if token.type in ("link_open", "image"):
                target = token.attrGet("src" if token.type == "image" else "href")
                if target:
                    yield _edge("references", target, location)
            elif token.type == "code_inline":
                for path in re.findall(r"(?:^|\s)((?:scripts|assets|references)/[\w./-]+)(?=\s|$)", token.content):
                    yield _edge("mentions-path", path, location)


def _skill_edges(fields, kind):
    tools = _field(fields, "allowed-tools")
    if tools is not None:
        # Keep each authored expression intact: Bash(...) can contain spaces.
        for value in _strings(tools):
            yield _edge("declares-allowed-tools", value, "frontmatter.allowed-tools")
    if "compatibility" in fields:
        yield _edge("declares-requirement", _field(fields, "compatibility"), "frontmatter.compatibility")
    if kind == "claude-skill" and _field(fields, "context") == "fork":
        yield _edge("delegates-to", _field(fields, "agent", "general-purpose"), "frontmatter.context")


def _host_edges(document, kind):
    if kind == "claude-plugin":
        roots = ["skills/"] + _strings(document.get("skills", []))
        for root in dict.fromkeys(roots):
            yield _edge("provides-skill-root", root, "default:skills/" if root == "skills/" else "/skills")
    elif kind == "claude-request":
        container = document.get("container", {})
        if isinstance(container, str):
            return  # Reused container ID: contents unknown from this request.
        entries = _mapping(container).get("skills", [])
        if not isinstance(entries, list):
            raise ValueError("container.skills must be an array")
        for index, item in enumerate(entries):
            item = _mapping(item)
            details = {"provider": _text(item.get("type"))}
            if "version" in item:
                details["requested_version"] = _text(item["version"])
            yield _edge("offers-skill", item.get("skill_id"), "/container/skills/" + str(index), **details)
    elif document.get("hook_event_name") == "PreToolUse" and document.get("tool_name") == "Skill":
        yield _edge("attempts-invocation", _mapping(document.get("tool_input")).get("skill"),
                    "/tool_input/skill", session=_text(document.get("session_id")))


def _read_input(path):
    with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NONBLOCK)) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Protocol input must be a regular file")
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("Protocol input exceeds 1 MiB")
    return raw


def inspect_document(path, kind="skill"):
    """Inspect one explicit input. Never visit link targets or execute directives."""
    if kind not in SOURCE_KINDS:
        raise ValueError("Unknown protocol input kind")
    path = Path(path)
    raw = _read_input(path)
    source = {"kind": kind, "file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}
    if kind in ("skill", "claude-skill", "claude-agent"):
        fields, body, offset = _frontmatter(raw.decode("utf-8"))
        fallback = path.resolve().parent.name if kind == "claude-skill" else None
        source["name"] = _text(_field(fields, "name", fallback))
        if kind == "claude-agent":
            edges = [_edge("preloads", name, "frontmatter.skills")
                     for name in _strings(_field(fields, "skills", []))]
        else:
            edges = list(_skill_edges(fields, kind))
        edges.extend(_markdown_edges(body, offset))
    else:
        document = _mapping(decode_json(raw))
        if kind == "claude-plugin":
            source["name"] = _text(document.get("name"))
        edges = list(_host_edges(document, kind))
    return {"schema_version": "skills-auditor-protocol-relations/v1", "source": source, "relations": edges}
