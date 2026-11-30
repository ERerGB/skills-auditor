"""Collect scoped native discovery and tool evidence in a prepared, disposable project."""
import asyncio
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

PROMPT = ("Use the employee expense review skill from the native skill list. "
          "If absent, stop. Use its instructions to read the expense template and return review_field. "
          "For Codex use a single cat command to read that file. For Claude use the Read tool.")


def read_command(command, project, template):
    """Accept only a direct cat of the expected file, optionally wrapped by the CLI shell."""
    try:
        args = shlex.split(command)
        if len(args) == 3 and Path(args[0]).name in ("bash", "sh", "zsh") and args[1] in ("-lc", "-c"):
            args = shlex.split(args[2])
        if args[:2] == ["cat", "--"]:
            args.pop(1)
        return len(args) == 2 and args[0] == "cat" and (project / args[1]).resolve() == template.resolve()
    except (OSError, ValueError):
        return False


def evidence(client, events, project, template, field):
    discovered = None
    reads = set()
    matched = False
    for event in events:
        if client == "codex":
            item = event.get("item", {})
            if (event.get("type") == "item.completed" and item.get("type") == "command_execution"
                    and item.get("exit_code") == 0 and read_command(item["command"], project, template)
                    and item.get("aggregated_output", "").strip() == field):
                matched = True
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            discovered = event.get("skills", []).count("expense-review") == 1
        for block in event.get("message", {}).get("content", []):
            if not isinstance(block, dict):
                continue
            if (event.get("type") == "assistant" and block.get("type") == "tool_use"
                    and block.get("name") == "Read" and isinstance(block.get("input", {}).get("file_path"), str)
                    and (project / block["input"]["file_path"]).resolve() == template.resolve()):
                reads.add(block["id"])
            if (event.get("type") == "user" and block.get("type") == "tool_result"
                    and block.get("tool_use_id") in reads and not block.get("is_error")):
                content = block.get("content", "")
                texts = [content] if isinstance(content, str) else [
                    part["text"] for part in content if part.get("type") == "text"]
                matched |= any(re.fullmatch(r"(?:\s*\d+[\t→ ]+)?"+re.escape(field), line.strip())
                               for value in texts for line in value.splitlines())
    return discovered, field if matched else None


def probe(client, project, event_dir):
    if client in ("cursor-grok", "dsh"):
        if __package__:
            from .runtime_probes import probe_runtime
        else:
            from runtime_probes import probe_runtime
        return probe_runtime(client, project)
    from skills_auditor.workspace.directory import _codex_entries

    executable = shutil.which("claude" if client == "claude-code" else "codex")
    result = dict(version=None, discovered=None, tool_value=None, unavailable=None, completed=False)
    if not executable:
        result["unavailable"] = "cli"
        return result
    version = subprocess.check_output([executable, "--version"], text=True, timeout=15)
    result["version"] = re.search(r"\b\d+\.\d+\.\d+(?:[-+][\w.-]+)?", version).group()
    native = ".agents" if client == "codex" else ".claude"
    entry = project / native / "skills/expense-review/SKILL.md"
    template = entry.parent / "assets/expense.txt"
    field = template.read_text().strip()
    if client == "codex":
        entries = asyncio.run(_codex_entries(str(project)))
        paths = [Path(row["path"]) for row in entries if row["name"] == "expense-review" and row["enabled"]]
        result["discovered"] = len(paths) == 1 and paths[0].samefile(entry)
        command = [executable, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--json", PROMPT]
        key = "OPENAI_API_KEY"
    else:
        command = [executable, "-p", "--verbose", "--output-format", "stream-json", "--tools", "Read,Skill",
                   "--allowedTools", "Read", "Skill", "--", PROMPT]
        key = "ANTHROPIC_API_KEY"
    if not os.environ.get(key):
        result["unavailable"] = "credential"
        return result
    event_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Codex exec accepts its own per-process API key override.
    if client == "codex":
        env["CODEX_API_KEY"] = env[key]
        env.pop("ANTHROPIC_API_KEY", None)
    else:
        env.pop("OPENAI_API_KEY", None)
    with (event_dir / (client + ".jsonl")).open("x+") as out, (event_dir / (client + ".stderr")).open("x+") as err:
        try:
            process = subprocess.run(command, cwd=project, env=env, stdout=out, stderr=err, timeout=120)
        except subprocess.TimeoutExpired:
            result["unavailable"] = "timeout"
            return result
        out.seek(0)
        raw = out.read()
        try:
            events = [json.loads(line) for line in raw.splitlines() if line.strip()]
        except json.JSONDecodeError:
            events = []

        discovery, value = evidence(client, events, project, template, field)
        if client == "claude-code":
            result["discovered"] = discovery
        result["tool_value"] = value
        result["completed"] = process.returncode == 0 and bool(events) and not any(e.get("is_error") for e in events)
        if not result["completed"]:
            err.seek(0)
            diagnostic = (err.read() + raw).lower()
            if any(marker in diagnostic for marker in ("unauthorized", "invalid api key", "invalid x-api-key", "authentication_error",
                                                        "not logged in", "401 unauthorized")):
                result["unavailable"] = "credential"
            elif client == "claude-code" and ("anthropic-workspace-id" in diagnostic
                                             or "not scoped to a workspace" in diagnostic):
                result["unavailable"] = "workspace-scope"
            elif any(marker in diagnostic for marker in ("error sending request", "connection error", "connection refused",
                                                         "failed to connect", "temporary failure in name resolution")):
                result["unavailable"] = "network"
    return result
