"""Read-only staging probes for clients that share the .agents/skills directory."""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


class Prerequisite(Exception):
    pass


def same_path(project, candidate, expected):
    return isinstance(candidate, str) and (project / candidate).resolve() == expected.resolve()


def dsh_evidence(events, project, entry, template, field):
    calls = {}
    discovered = matched = False
    body = entry.read_text().split("---", 2)[2].strip()
    for event in events:
        ref = event.get("callId")
        if not isinstance(ref, str):
            continue
        if event.get("type") == "tool_call":
            calls[ref] = event
        if event.get("type") != "tool_result" or event.get("status") != "completed":
            continue
        call = calls.pop(ref, {})
        args = call.get("input", {})
        content = event.get("result", "")
        if not isinstance(args, dict) or not isinstance(content, str):
            continue
        if call.get("tool") == "skill" and args.get("name") == "expense-review":
            discovered |= '<skill_content name="expense-review">' in content and body in content
        if call.get("tool") == "read" and same_path(project, args.get("file_path"), template):
            matched |= ("1: " + field) in content.splitlines()
    return discovered, field if matched else None


async def cursor_catalog(executable, project, env):
    """Ask a fresh ACP session for the project's commands and account's available models."""
    proc = await asyncio.create_subprocess_exec(
        executable, "acp", cwd=project, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=1024 * 1024)

    def send(seq, method, params):
        proc.stdin.write((json.dumps(dict(jsonrpc="2.0", id=seq, method=method, params=params)) + "\n").encode())

    try:
        send(1, "initialize", dict(protocolVersion=1, clientCapabilities={}))
        models = commands = None
        while models is None or commands is None:
            line = await proc.stdout.readline()
            if not line:
                raise ValueError("Cursor catalog closed")
            msg = json.loads(line)
            if "error" in msg:
                if msg["error"].get("code") == -32000:
                    raise Prerequisite("credential")
                raise ValueError("Cursor catalog error")
            if msg.get("id") == 1:
                send(2, "session/new", dict(cwd=str(project), mcpServers=[]))
            elif msg.get("id") == 2:
                models = msg["result"]["models"]["availableModels"]
            elif msg.get("method") == "session/update":
                update = msg["params"]["update"]
                if update["sessionUpdate"] == "available_commands_update":
                    commands = update["availableCommands"]
        discovered = sum(item["name"] == "expense-review" for item in commands) == 1
        return discovered, models
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.communicate()


GROK_ID = r"grok(?:[-.][a-z0-9.-]{1,50})?"


def choose_grok(models):
    available = [m for m in models if re.fullmatch(GROK_ID, m["modelId"])]
    return next((m for m in available if m["modelId"] == "grok-4.7"), next(iter(available), None))


def cursor_cli_models(executable, project, env):
    proc = subprocess.run([executable, "--list-models"], env=env, cwd=project,
                          capture_output=True, text=True, timeout=30)
    if proc.returncode:
        raise Prerequisite("model-catalog")
    models = []
    for line in proc.stdout.splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        row = re.fullmatch(r"([a-zA-Z0-9][a-zA-Z0-9._-]*) - (.+)", line)
        if row:
            models.append(dict(modelId=row[1], name=re.sub(r" \((?:current|default|current, default)\)$", "", row[2])))
        elif re.fullmatch(GROK_ID, line):
            models.append(dict(modelId=line, name=line))
    if not models:
        raise Prerequisite("model-catalog")
    return models


def cursor_copy_control(executable, entry, env):
    # Keep the actual installation intact. A control can explain a failed native scan only.
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        subprocess.run(["git", "init", "-q", project], check=True)
        shutil.copytree(entry.parent, project / ".agents/skills/expense-review")
        found, _ = asyncio.run(asyncio.wait_for(cursor_catalog(executable, project, env), 30))
        return found


def cursor_read(events, project, template, field):
    for event in events:
        if event.get("type") != "tool_call" or event.get("subtype") != "completed":
            continue
        read = event.get("tool_call", {}).get("readToolCall", {})
        if same_path(project, read.get("args", {}).get("path"), template):
            content = read.get("result", {}).get("success", {}).get("content")
            if isinstance(content, str) and content.strip() == field:
                return field
    return None


def probe_runtime(client, project):
    cursor = client == "cursor-grok"
    executable = shutil.which("cursor-agent" if cursor else "dsh")
    key = "CURSOR_API_KEY" if cursor else "DEEPSEEK_API_KEY"
    result = dict(version=None, discovered=None, tool_value=None, completed=False, unavailable=None)
    if not executable:
        result["unavailable"] = "cli"
        return result
    version = subprocess.check_output([executable, "--version"], text=True, timeout=20)
    result["version"] = re.search(r"\b\d+\.\d+\.\d+(?:[-+][\w.-]+)?", version).group()
    if not os.environ.get(key):
        result["unavailable"] = "credential"
        return result
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", key) if k in os.environ}
    entry = project / ".agents/skills/expense-review/SKILL.md"
    template = entry.parent / "assets/expense.txt"
    field = template.read_text().strip()
    prompt = "Use the employee expense review skill from your native list. Follow its instructions and use the read tool to read the expense template."
    try:
        if cursor:
            found, models = asyncio.run(asyncio.wait_for(cursor_catalog(executable, project, env), 40))
            result["discovered"] = found
            facts = result["cursor_catalog"] = {"acp_models": len(models)}
            if not found and not entry.resolve().is_relative_to((project / ".agents/skills").resolve()):
                facts["external_entry_copy_discovered"] = cursor_copy_control(executable, entry, env)
            model = choose_grok(models)
            if not model:
                models = cursor_cli_models(executable, project, env)
                facts["cli_models"] = len(models)
                model = choose_grok(models)
            if not model:
                raise Prerequisite("grok-unavailable")
            facts["requested_model"] = model["modelId"]
            command = [executable, "--trust", "--mode", "ask", "--model", model["modelId"],
                       "--print", "--output-format", "stream-json", prompt]
        else:
            command = [executable, "headless", "--json", "--permission-mode", "read-only",
                       "--approval-policy", "never", prompt + " Load the skill using the skill tool first."]
        proc = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True, timeout=120)
        if proc.returncode:
            diagnostic = (proc.stderr + proc.stdout).lower()
            if any(s in diagnostic for s in ("insufficient balance", "insufficient_quota", "insufficient credits", "payment required")):
                raise Prerequisite("provider-balance")
            if "rate_limit_exceeded" in diagnostic or "rate limit reached" in diagnostic:
                raise Prerequisite("provider-rate-limit")
            if any(s in diagnostic for s in ("unauthorized", "invalid api key", "authentication", "not logged in")):
                raise Prerequisite("credential")
            if any(s in diagnostic for s in ("connection refused", "failed to connect", "enotfound")):
                raise Prerequisite("network")
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        last = events[-1] if events else {}
        if cursor:
            session_models = [e.get("model") for e in events if e.get("type") == "system" and e.get("subtype") == "init"]
            display = session_models[0] if len(session_models) == 1 else None
            # The init event exposes the effective display name, including effort variants.
            if isinstance(display, str) and re.fullmatch(r"grok(?:[- .][a-z0-9 .()_-]{1,60})?", display, re.I):
                result["model"] = display
            else:
                facts["session_model"] = "other" if display else "absent"
            result["tool_value"] = cursor_read(events, project, template, field)
            finished = last.get("type") == "result" and last.get("subtype") == "success" and last.get("is_error") is False
        else:
            result["discovered"], result["tool_value"] = dsh_evidence(events, project, entry, template, field)
            finished = last.get("type") == "final" and (last.get("reason") or {}).get("kind") == "completed"
        result["completed"] = proc.returncode == 0 and finished
    except (TimeoutError, subprocess.TimeoutExpired):
        result["unavailable"] = "timeout"
    except Prerequisite as exc:
        result["unavailable"] = str(exc)
    return result
