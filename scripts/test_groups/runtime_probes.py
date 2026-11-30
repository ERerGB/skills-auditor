"""Read-only staging probes for clients that share the .agents/skills directory."""
import asyncio
import json
import os
import re
import shutil
import subprocess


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
            model = next((m for m in models if re.fullmatch(r"grok[-.][a-z0-9.-]{1,50}", m["modelId"])), None)
            if not model:
                raise Prerequisite("grok-unavailable")
            command = [executable, "--trust", "--mode", "ask", "--model", model["modelId"],
                       "--print", "--output-format", "stream-json", prompt]
        else:
            command = [executable, "headless", "--json", "--permission-mode", "read-only",
                       "--approval-policy", "never", prompt + " Load the skill using the skill tool first."]
        proc = subprocess.run(command, cwd=project, env=env, capture_output=True, text=True, timeout=120)
        if proc.returncode:
            diagnostic = (proc.stderr + proc.stdout).lower()
            if any(s in diagnostic for s in ("unauthorized", "invalid api key", "authentication", "not logged in")):
                raise Prerequisite("credential")
            if any(s in diagnostic for s in ("connection refused", "failed to connect", "enotfound")):
                raise Prerequisite("network")
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        last = events[-1] if events else {}
        if cursor:
            session_models = [e.get("model") for e in events if e.get("type") == "system" and e.get("subtype") == "init"]
            if (len(session_models) == 1 and isinstance(session_models[0], str)
                    and session_models[0].lower().startswith("grok")
                    and session_models[0] in (model["modelId"], model["name"])):
                result["model"] = model["modelId"]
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
