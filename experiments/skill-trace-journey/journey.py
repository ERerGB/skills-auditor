"""Generate and observe Skill Trace journeys. Run artifacts are private by default."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import time

ROOTS = {"codex": ".agents/skills", "claude-code": ".claude/skills", "cursor": ".cursor/skills"}
ENTRY = {"codex": "[@Skill Trace](plugin://skill-trace@skills-auditor-local)",
         "claude-code": "/skill-trace:skill-trace", "cursor": "@SkillTrace"}
WHEEL_SHA256 = "f05436160927336a838544e975a7d4c46f25b392c98f3136c9ea4d6f2c7c455f"
SCENARIOS = ("parent", "child", "independent", "empty", "bare", "transition")
QUESTION = "看看这个项目里有没有同名技能"
HISTORY = "刚才读取了哪些技能？"
FOLLOWUP = "那这个项目里有没有同名技能？"


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(tree):
    items = {}
    for path in sorted(tree.rglob("*")):
        mode = path.lstat().st_mode
        value = os.readlink(path) if stat.S_ISLNK(mode) else digest(path) if stat.S_ISREG(mode) else None
        items[path.relative_to(tree).as_posix()] = [mode, value]
    return items


def difference(before, after):
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def fixture(run, host, scenario, *, distinct_child=False):
    run.mkdir(mode=0o700, parents=True, exist_ok=False)
    tree = run / "fixture"
    root = ROOTS[host]
    for repo in ("parent", "independent", "empty"):
        subprocess.run(["git", "init", "-q", str(tree / repo)], check=True)
    child = "parent/module"
    groups = {"parent": [("parent-one", "parent-only"), ("parent-two", "parent-only")],
              child: [("review-one", "child-review"), ("review-two", "triage" if distinct_child else "child-review")],
              "independent": [("review-one", "child-review"), ("triage", "triage")]}
    for project, skills in groups.items():
        for folder, name in skills:
            path = tree / project / root / folder / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"---\nname: {name}\ndescription: Inspect the local example.\n---\n# {folder}\n")
    project = {"child": child, "transition": child, "bare": child}.get(scenario, scenario)
    cwd = tree / project
    if scenario == "transition":
        log = cwd / ".skills-auditor-local/sensors/2026-12-03" / f"{host}.jsonl"
        log.parent.mkdir(parents=True)
        path = str(cwd / root / "review-one/SKILL.md")
        event = dict(schema_version=1, provider=host, source="hook", operation="read", tool_name="Read",
                     event_type="skill_file_access", session_id="synthetic-62", event_id="synthetic-read-1",
                     timestamp="2026-12-03T00:00:00+00:00", cwd=str(cwd), skill_name="review-one",
                     path=path, skill_path=path, metadata={"hook_event_name": "PreToolUse", "skill_trace": 1})
        log.write_text(json.dumps(event) + "\n")
    skills = groups.get(project, [])
    pairs = skills if len(skills) == 2 and skills[0][1] == skills[1][1] else []
    expected = dict(project=project, scanned_roots=[root] if project in groups else [],
                    skill_count=len(groups.get(project, [])), duplicate_name=pairs[0][1] if pairs else None,
                    paths=[f"{root}/{folder}/SKILL.md" for folder, _ in pairs],
                    inventory="duplicate" if pairs else "unique" if project in groups else "no-root")
    if scenario == "transition":
        expected["access_paths"] = [f"{root}/review-one/SKILL.md"]
    save(run / "expected.json", expected)
    return cwd


def client_command(host, cli, runtime, cwd, prompt, session):
    if host == "codex":
        if session:
            return [cli, "exec", "resume", "--json", session, prompt]
        return [cli, "exec", "--sandbox", "read-only", "--json", prompt]
    if host == "cursor":
        args = [cli, "-p", "--sandbox", "enabled", "--trust", "--workspace", str(cwd),
                "--output-format", "stream-json"]
    else:
        base = shlex.quote(str(runtime)) + " -I -B -m skills_auditor "
        allowed = ["plugin audit --host claude-code --project .", "skill-trace check",
                   "audit-sensor-logs", "aggregate-sensor-claims"]
        args = [cli, "-p", "--verbose", "--output-format", "stream-json", "--tools", "Read,Glob,Grep,Skill,Bash",
                "--allowedTools", "Read", "Glob", "Grep", "Skill", *[f"Bash({base}{cmd})" for cmd in allowed]]
    if session:
        args += ["--resume", session]
    return [*args, "--", prompt]


def session_id(events):
    for event in events:
        if event.get("session_id") or event.get("thread_id"):
            return event.get("session_id") or event["thread_id"]
    return None


def events_from(path):
    for line in path.read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def run_client(args, cwd, *, prompts=None, explicit=None, candidate=None, hook_events=False):
    run = args.output
    save(run / "candidate.json", dict(wheel_sha256=candidate or WHEEL_SHA256, runtime=str(args.runtime)))
    tree = run / "fixture"
    host = args.host
    env = os.environ.copy()
    pref = run / "skill-trace.json"
    save(pref, {"schema_version": 1, "enabled": False, "updated_at": "2026-12-03T00:00:00+00:00"})
    env.update(SKILLS_AUDITOR_SKILL_TRACE="0", SKILLS_AUDITOR_SKILL_TRACE_CONFIG=str(pref))
    if host == "codex" and env.get("OPENAI_API_KEY"):
        env.setdefault("CODEX_API_KEY", env["OPENAI_API_KEY"])
    try:
        probe = subprocess.run([args.cli, "--version"], capture_output=True, text=True, env=env,
                               check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        save(run / "stop.json", dict(step="cli version", error=str(exc), started=False))
        raise
    version = probe.stdout.strip()
    turns = prompts or ([HISTORY, FOLLOWUP] if args.scenario == "transition" else [QUESTION])
    if explicit is None:
        explicit = args.scenario != "bare"
    before = snapshot(tree)
    save(run / "before.json", before)
    session = None
    for number, text in enumerate(turns, 1):
        prompt = f"{ENTRY[host]} {text}" if number == 1 and explicit else text
        command = client_command(host, args.cli, args.runtime, cwd, prompt, session)
        if hook_events and host == "claude-code":
            command.insert(1, "--include-hook-events")
        prefix = f"turn-{number}"
        out = run / (prefix + ".jsonl")
        pref_before = digest(pref) if pref.exists() else None
        start = time.monotonic()
        with out.open("x") as stdout, (run / (prefix + ".err")).open("x") as stderr:
            try:
                code = subprocess.run(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                      stdout=stdout, stderr=stderr, timeout=args.timeout).returncode
            except subprocess.TimeoutExpired:
                code = 124
        elapsed = round(time.monotonic() - start, 2)
        actual = session_id(events_from(out))
        after = snapshot(tree)
        save(run / (prefix + ".after.json"), after)
        save(run / (prefix + ".json"), dict(run_id=run.name, host=host, cli_version=version, prompt=prompt,
             session=actual, resume_requested=session, exit=code, seconds=elapsed,
             delta=difference(before, after), preference_before=pref_before,
             preference_after=digest(pref) if pref.exists() else None))
        if code or not actual or (session and actual != session):
            save(run / "stop.json", dict(step=prefix, exit=code, session_observed=bool(actual),
                                         resume_matches=actual == session if session else None))
            break
        session = actual
        before = after


def verify_candidate(wheel, runtime, expected=None):
    expected = expected or WHEEL_SHA256
    if digest(wheel) != expected:
        raise ValueError("wheel digest differs from the pinned candidate")
    probe = ("import importlib.metadata as m,json; "
             "print(json.loads(m.distribution('skills-auditor').read_text('direct_url.json'))"
             "['archive_info']['hashes']['sha256'])")
    installed = subprocess.check_output([runtime, "-I", "-B", "-c", probe], text=True).strip()
    if installed != expected:
        raise ValueError("installed distribution differs from the pinned candidate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run"))
    parser.add_argument("host", choices=ROOTS)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("output", type=Path, help="new private directory outside all project trees")
    parser.add_argument("--cli", help="host executable (default: native CLI on PATH)")
    parser.add_argument("--runtime", help="exact Python executable bound by the deployed plugin")
    parser.add_argument("--wheel", type=Path, help="candidate wheel used for the deployment")
    parser.add_argument("--timeout", type=int, default=240, help="seconds per turn")
    args = parser.parse_args()
    if args.action == "run":
        if not args.wheel or not args.runtime:
            parser.error("run requires --wheel and --runtime for candidate identity")
        verify_candidate(args.wheel, args.runtime)
    args.cli = args.cli or {"claude-code": "claude", "cursor": "cursor-agent", "codex": "codex"}[args.host]
    args.output = args.output.resolve()
    cwd = fixture(args.output, args.host, args.scenario)
    if args.action == "run":
        run_client(args, cwd)
    print(cwd)


if __name__ == "__main__":
    main()
