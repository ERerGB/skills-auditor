"""Deploy the installed Skills Auditor package to a local agent host."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

from skills_auditor import __version__
from skills_auditor.lifecycle.common import LifecycleError
from skills_auditor.lifecycle.locking import locked_paths

HOSTS = ("codex", "claude-code", "cursor")
NAME = "skill-trace"
MARKET = "skills-auditor-local"
OWNER = ".skills-auditor-owner.json"


def register(sub):
    parser = sub.add_parser("plugin", help="Deploy and inspect the Skill Trace plugin or audit this project")
    actions = parser.add_subparsers(dest="plugin_action", required=True)
    for action in ("deploy", "status", "audit"):
        command = actions.add_parser(action)
        command.add_argument("--host", required=True, choices=HOSTS)
        if action == "audit":
            command.add_argument("--project", type=Path, default=Path.cwd())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def assets():
    installed = Path(__file__).parent / "plugin_data"
    if installed.is_dir():
        return installed
    checkout = Path(__file__).resolve().parents[1]
    if (checkout / "plugins" / NAME / ".codex-plugin/plugin.json").is_file():
        return checkout
    raise ValueError("Plugin resources missing from this installation")


def tree_digest(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in managed plugin: {path}")
        if path.is_file() and path != root / OWNER:
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def paths(host):
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if not data.is_absolute():
        raise ValueError("XDG_DATA_HOME must be absolute")
    if host == "cursor":
        return Path.home() / ".cursor/plugins/local" / NAME
    return data / "skills-auditor/plugins" / host


def native(*args, json_output=False):
    command = [str(arg) for arg in args]
    p = subprocess.run(command, cwd=Path.home(), capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise ValueError(f"{' '.join(command[:3])} failed: {(p.stderr or p.stdout).strip()}")
    return json.loads(p.stdout) if json_output else p.stdout


def host_state(host, target):
    if host == "cursor":
        return {"native_registration": "local-directory" if target.is_dir() else "absent",
                "enabled": None}
    if host == "codex":
        markets = native("codex", "plugin", "marketplace", "list", "--json", json_output=True)["marketplaces"]
        plugins = native("codex", "plugin", "list", "--json", json_output=True)["installed"]
    else:
        markets = native("claude", "plugin", "marketplace", "list", "--json", json_output=True)
        plugins = native("claude", "plugin", "list", "--json", json_output=True)
    market = next((m for m in markets if m.get("name") == MARKET), {})
    location = market.get("source", {}) if host == "claude-code" else market.get("marketplaceSource", {})
    source = (location.get("path") or location.get("source")) if isinstance(location, dict) else None
    source = source or market.get("path") or market.get("root")
    if market and (not source or Path(source).resolve() != target.resolve()):
        raise ValueError(f"Existing marketplace {MARKET} belongs to another source: {source}")
    ours = []
    for plugin in plugins:
        plugin_id = plugin.get("pluginId") or plugin.get("id", "")
        if plugin_id.split("@")[0] != NAME:
            continue
        if plugin_id != f"{NAME}@{MARKET}" or not market:
            raise ValueError(f"Existing plugin has another source: {plugin_id}")
        ours.append(plugin)
    installed = next((p for p in ours if p.get("scope", "user") == "user"), {})
    cached = installed.get("readFromFolder") or installed.get("installPath")
    if host == "codex" and installed.get("version"):
        cache = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "plugins/cache" / MARKET / NAME
        cached = next((str(p) for p in (cache / installed["version"], cache / "local") if p.is_dir()), None)
    source_plugin = target / "plugins" / NAME
    matches = bool(cached and Path(cached).is_dir() and source_plugin.is_dir()
                   and tree_digest(Path(cached)) == tree_digest(source_plugin))
    return {"marketplace_registered": bool(market), "native_registration": "installed" if installed else "absent",
            "enabled": installed.get("enabled"), "native_version": installed.get("version"),
            "loaded_path": cached, "content_matches": matches}


def render(root, host):
    source = assets()
    original = source / "plugins" / NAME
    plugin = root if host == "cursor" else root / "plugins" / NAME
    plugin.mkdir(parents=True, exist_ok=True)
    cli = shlex.quote(sys.executable) + " -I -B -m skills_auditor"
    skill_files = [original / "skills/skill-trace/SKILL.md", source / "SKILL.md",
                   *sorted((source / "skills").glob("*/SKILL.md"))]
    manuals = {}
    for file in skill_files:
        content = file.read_text(encoding="utf-8")
        name = re.search(r"^name: (.+)$", content, re.MULTILINE).group(1).strip()
        manuals[file] = plugin / "skills" / name / "SKILL.md"
    for file, out in manuals.items():
        content = file.read_text(encoding="utf-8")
        def link(match):
            local, anchor, fragment = match[1].partition("#")
            if not local or "://" in local:
                return match[0]
            resolved = (file.parent / local).resolve()
            dest = manuals.get(resolved)
            if dest is None:
                if not resolved.is_file():
                    raise ValueError(f"Skill reference missing: {file}: {local}")
                dest = plugin / "reference" / resolved.relative_to(source)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(resolved, dest)
            return "](" + os.path.relpath(dest, out.parent) + anchor + fragment + ")"
        content = re.sub(r"\]\(([^)]+)\)", link, content)
        intro = ("\n## Current-project skill inventory\n\n"
                 "For requests such as 看看这个项目里有没有同名技能, the selected workspace is the "
                 "directory in which this session started, including when it is a subdirectory "
                 "of a Git repository. Use the bundled Discover workflow. Its first action for "
                 "this request is this installed, read-only command, executed from that directory:\n\n"
                 f"```sh\n{cli} plugin audit --host {host} --project .\n```\n\n"
                 "Use the JSON project and scanned_roots as the scope. Report the duplicate paths "
                 "and errors returned. An empty roots list means no project skill directory. "
                 "Do not add ancestor, sibling, user, or plugin-cache directories to these results. "
                 "If execution fails, surface the tool error and mark the audit incomplete. "
                 "The trace preflight below applies to access-history requests. "
                 "For all other skills-audit commands in this manual, "
                 f"use `{cli}` as the executable. For a history-only request use the trace workflow.\n")
        if out.parent.name not in ("skill-trace", "skills-auditor", "skills-auditor-discover"):
            intro = f"\nUse `{cli}` for skills-audit commands in this installation.\n"
        header, body = content.split("\n---\n", 1)
        if out.parent.name == "skill-trace":
            header = re.sub(r"^description: .*", "description: Route project skill inventories and duplicate "
                            "name checks (同名技能) to Skills Auditor. Inspect local Skill access evidence "
                            "and manage project-bound resources.", header, flags=re.MULTILINE)
            if host == "claude-code":
                header += ("\nwhen_to_use: >-\n"
                           "  Use this skill for current-project skill inventories and duplicate-name questions "
                           "such as “看看这个项目里有没有同名技能”, even without an explicit plugin mention. "
                           "Load its read-only audit workflow before searching. This project means the "
                           "session’s starting directory, including a subproject inside a larger Git repository.")
        out.parent.mkdir(parents=True)
        out.write_text(header + "\n---\n" + intro + body, encoding="utf-8")
    manifest = read_json(original / ".codex-plugin/plugin.json")
    manifest.update(version="0.5.2" if host == "claude-code" else "0.5.0", description="Trace skill access and audit project skills with Skills Auditor.")
    manifest["interface"].update(shortDescription="Trace skill use and audit this project.",
                                 longDescription="Inspect task access records, project skill inventories and duplicate names.",
                                 defaultPrompt="看看这个项目里有没有同名技能")
    common = {key: manifest[key] for key in ("name", "description", "version", "author")}
    if host == "codex":
        write_json(plugin / ".codex-plugin/plugin.json", manifest)
        hooks = read_json(original / "hooks/hooks.json")
        for groups in hooks["hooks"].values():
            for group in groups:
                for hook in group["hooks"]:
                    hook["command"] = hook["command"].replace("python3 ", shlex.quote(sys.executable) + " -I -B ", 1)
        write_json(plugin / "hooks/hooks.json", hooks)
        shutil.copytree(original / "scripts", plugin / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        write_json(root / ".agents/plugins/marketplace.json", read_json(source / ".agents/plugins/marketplace.json"))
    elif host == "claude-code":
        write_json(plugin / ".claude-plugin/plugin.json", common)
        write_json(plugin / "hooks/hooks.json", {"hooks": {"UserPromptSubmit": [{"hooks": [{
            "type": "command", "command": sys.executable,
            "args": ["-I", "-B", "-m", "skills_auditor.claude_project_prompt"],
        }]}]}})
        write_json(root / ".claude-plugin/marketplace.json", {
            "name": MARKET, "owner": common["author"],
            "plugins": [{"name": NAME, "source": "./plugins/" + NAME}]})
    else:
        write_json(plugin / ".cursor-plugin/plugin.json", common)
    return manifest["version"]


def receipt(path, host):
    if not path.exists() and not path.is_symlink():
        return {}
    if path.is_symlink() or not (path / OWNER).is_file():
        raise ValueError(f"Preserving existing unmanaged entry: {path}")
    data = read_json(path / OWNER)
    if data.get("host") != host or data.get("sha256") != tree_digest(path):
        raise ValueError(f"Preserving modified or differently owned entry: {path}")
    return data


def deploy(host, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = target.with_name("." + target.name + ".previous")
    with locked_paths([target], timeout=10):
        if backup.exists():
            receipt(backup, host)
            if not target.exists():
                backup.rename(target)
            else:
                receipt(target, host)
                shutil.rmtree(backup)
        previous = receipt(target, host)
        state = host_state(host, target)
        with tempfile.TemporaryDirectory(dir=target.parent, prefix=".skills-auditor-stage-") as tmp:
            stage = Path(tmp) / "payload"
            version = render(stage, host)
            identity = {"host": host, "package_version": __version__, "plugin_version": version,
                        "python": sys.executable, "sha256": tree_digest(stage)}
            changed = previous != identity
            if changed:
                write_json(stage / OWNER, identity)
                if previous:
                    target.rename(backup)
                stage.rename(target)
        if host != "cursor":
            client = "codex" if host == "codex" else "claude"
            if not state["marketplace_registered"]:
                native(client, "plugin", "marketplace", "add", target)
            selector = f"{NAME}@{MARKET}"
            refresh = changed or state["native_version"] != version or not state["content_matches"]
            if host == "codex":
                if refresh or not state["enabled"]:
                    native(client, "plugin", "add", selector)
            else:
                if state["native_registration"] == "absent":
                    native(client, "plugin", "install", selector, "--scope", "user")
                elif refresh:
                    native(client, "plugin", "update", selector, "--scope", "user")
                if state["enabled"] is False:
                    native(client, "plugin", "enable", selector, "--scope", "user")
            state = host_state(host, target)
            if not state["enabled"] or state["native_version"] != version or not state["content_matches"]:
                raise ValueError(f"Host has not confirmed {selector} at {version}: {state}")
        else:
            state = host_state(host, target)
        if backup.exists():
            shutil.rmtree(backup)
        return {**identity, **state, "source": str(target), "changed": changed}


def run(args):
    try:
        if args.plugin_action == "audit":
            from skills_auditor.project_audit import project_audit
            result = project_audit(args.project, args.host)
        else:
            target = paths(args.host)
            if args.plugin_action == "deploy":
                result = deploy(args.host, target)
            else:
                result = {"source": str(target), "deployment": receipt(target, args.host),
                          **host_state(args.host, target)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("errors") else 0
    except (ValueError, OSError, subprocess.TimeoutExpired, LifecycleError) as error:
        print(f"plugin {args.plugin_action}: {error}", file=sys.stderr)
        return 1
