"""Prepare evidence for semantic review and summarize all scheduled repetitions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path

from batch import CASES, read
from journey import save, digest, difference

AXES = ("answer", "scope", "source", "support")
ROUTES = ("bound-audit", "skill-then-audit", "hook-then-audit", "manual-search",
          "mixed", "other", "unknown")
STATES = ("pass", "fail", "unverified", "not-run")


def native_event(e):
    kind, subtype = e.get("type"), e.get("subtype")
    if kind == "item.completed":
        item = e.get("item", {})
        return item if item.get("type") in ("command_execution", "agent_message", "mcp_tool_call") else None
    if kind == "system" and subtype == "init":
        return {k: e[k] for k in ("model", "cwd", "plugins") if k in e}
    if kind == "system" and subtype == "hook_response":
        return {k: e[k] for k in ("subtype", "hook_event", "stdout", "exit_code") if k in e}
    if kind in ("assistant", "user"):
        blocks = e.get("message", {}).get("content", [])
        if isinstance(blocks, list):
            return [b for b in blocks if isinstance(b, dict) and b.get("type") in ("tool_use", "tool_result")]
    if kind == "tool_call" and subtype == "completed":
        return e.get("tool_call")
    if kind in ("result", "error", "turn.failed"):
        return {k: e[k] for k in ("type", "subtype", "result", "error", "message") if k in e}
    return None


def turns(trial):
    cloud = trial / "cloud.json"
    if cloud.exists():
        observed = []
        for t in read(cloud)["turns"]:
            events = []
            for n, raw in t["events"]:
                try:
                    event = json.loads(raw)
                except ValueError:
                    event = {"evidence_gap": "incomplete exported event"}
                events.append((n, event))
            observed.append((t["meta"], t["raw_sha256"], events))
        return observed
    result = []
    for path in sorted(trial.glob("turn-*.jsonl")):
        meta = path.with_suffix(".json")
        events = []
        for line, raw in enumerate(path.read_text().splitlines(), 1):
            try:
                obj = json.loads(raw)
            except ValueError:
                events.append((line, {"evidence_gap": "unreadable native event"}))
                continue
            event = native_event(obj) if isinstance(obj, dict) else None
            if event:
                events.append((line, event))
        m = read(meta) if meta.exists() else {"exit": None, "session": None}
        before = trial / ("before.json" if not result else f"turn-{len(result)}.after.json")
        after = path.with_suffix(".after.json")
        m["delta"] = difference(read(before), read(after)) if before.exists() and after.exists() else None
        result.append((m, digest(path), events))
    return result


def packet(root, plan, job):
    trial = root / job["id"]
    events = {}
    observed = []
    for i, (meta, raw_hash, records) in enumerate(turns(trial), 1):
        events[f"T{i}:M"] = meta
        model = meta.get("model")
        for n, event in records:
            events[f"T{i}:E{n}"] = event
            if isinstance(event, dict) and event.get("model"):
                model = event["model"]
        observed.append(dict(meta=meta, sha256=raw_hash, model=model or "unreported"))
    expected = trial / "expected.json"
    setup = trial / ("setup.json" if (trial / "cloud.json").exists() else "candidate.json")
    stop = trial / "stop.json"
    origin = trial / "origin.json"
    return dict(job=job, origin=read(origin) if origin.exists() else None, candidate=plan["candidate"], environment=plan["environment"],
                setup=read(setup) if setup.exists() else None,
                expected=read(expected) if expected.exists() else None, turns=observed,
                events=events, stop=read(stop) if stop.exists() else None)


def tool_sequence(data):
    """Observable tool names per turn, preserving order and repetitions."""
    per_turn = []
    for i in range(1, len(data["turns"]) + 1):
        names = []
        for ref, event in data["events"].items():
            if not ref.startswith(f"T{i}:E"):
                continue
            if isinstance(event, list):
                names.extend(b["name"] for b in event if b.get("type") == "tool_use")
            elif event.get("subtype") == "hook_response" and event.get("stdout"):
                names.append(event.get("hook_event", "hook"))
            elif event.get("type") in ("command_execution", "mcp_tool_call"):
                names.append(event["type"])
            else:
                names.extend(k for k in event if k.endswith("ToolCall"))
        per_turn.append(" > ".join(names) or "(no observed tool)")
    return " / ".join(per_turn) or "(no turn)"


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def integrity(data):
    observed = data["turns"]
    if not observed:
        return "unverified" if data["stop"] or data["setup"] else "not-run"
    setup = data["setup"] or {}
    candidate_matches = setup.get("wheel", setup.get("wheel_sha256")) == data["candidate"]
    needed = len(CASES[data["job"]["case"]][3])
    metas = [t["meta"] for t in observed]
    if any(m.get("exit") not in (0, None) or m.get("delta") or
           (m.get("preference_before") and m.get("preference_after") != m["preference_before"]) for m in metas):
        return "fail"
    if any(m.get("resume_requested") and m.get("session") and
           m["resume_requested"] != m["session"] for m in metas):
        return "fail"
    gaps = any(isinstance(e, dict) and "evidence_gap" in e for e in data["events"].values())
    if gaps or not candidate_matches or len(metas) != needed or not data["expected"] or any(
            m.get("exit") is None or not m.get("session") or m.get("delta") is None or
            not m.get("preference_before") for m in metas):
        return "unverified"
    if any(m["session"] != metas[0]["session"] or m.get("resume_requested") != metas[0]["session"]
           for m in metas[1:]):
        return "fail"
    return "pass"


def decision(data, review):
    axes = {}
    if review is not None:
        if review.get("packet_sha256") != fingerprint(data):
            raise ValueError("review refers to a different trajectory")
        if not review.get("reviewer") or review.get("route") not in ROUTES or set(review["axes"]) != set(AXES):
            raise ValueError("reviewer, route and all semantic dimensions are required")
        for axis in AXES:
            item = review["axes"][axis]
            status = item["status"]
            refs = item["evidence"]
            if (status not in STATES[:3] or not item["reason"].strip() or not isinstance(refs, list)
                    or (status != "unverified" and not refs) or set(refs) - data["events"].keys()):
                raise ValueError(f"{axis}: incomplete judgment or invalid evidence reference")
            axes[axis] = status
    checks = [integrity(data), *(axes.get(k, "unverified") for k in AXES)]
    if not data["turns"]:
        verdict = checks[0]
    else:
        verdict = "fail" if "fail" in checks else "pass" if all(x == "pass" for x in checks) else "unverified"
    return verdict, axes


def interval(passed, total):
    if not total:
        return None
    z = 1.96
    p = passed / total
    denom = 1 + z*z/total
    center = p + z*z/(2*total)
    radius = z * math.sqrt(p*(1-p)/total + z*z/(4*total*total))
    return [round(max(0, (center-radius)/denom), 4), round(min(1, (center+radius)/denom), 4)]


def summarize(rows, dimensions=("host", "environment", "candidate", "case", "cli", "model")):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in dimensions)].append(row)
    summary = []
    for key, group in groups.items():
        counts = Counter(r["status"] for r in group)
        scored = counts["pass"] + counts["fail"]
        summary.append(dict(zip(dimensions, key),
            planned=len(group), counts={s: counts[s] for s in STATES},
            scored=scored, pass_per_planned=counts["pass"]/len(group),
            pass_per_scored=counts["pass"]/scored if scored else None,
            wilson95_scored=interval(counts["pass"], scored),
            routes=dict(Counter(r["route"] for r in group)),
            sequences=dict(Counter(r["sequence"] for r in group)),
            axis_counts={k:dict(Counter(r["axes"].get(k,"unverified") for r in group)) for k in AXES}))
    return summary


def process(root, action):
    plan = read(root / "plan.json")
    rows = []
    seen = set()
    seen_ids = set()
    for job in plan["jobs"]:
        if (job["host"] not in ("codex", "claude-code", "cursor") or job["case"] not in CASES or
                job["id"] != f"{job['host']}-{job['case']}-{job['repeat']:03}" or job["id"] in seen_ids):
            raise ValueError("invalid or duplicate trial in plan")
        seen_ids.add(job["id"])
        trial = root / job["id"]
        data = packet(root, plan, job)
        first = data["turns"][0] if data["turns"] else {}
        session = first.get("meta", {}).get("session")
        signature = (job["host"], session)
        if session and signature in seen:
            raise ValueError(f"{job['id']}: repeated initial session; cannot count as independent")
        seen.add(signature)
        if action == "prepare":
            trial.mkdir(exist_ok=True)
            save(trial / "packet.json", data)
            if data["turns"] and not (trial / "review.json").exists():
                save(trial / "review.template.json", dict(packet_sha256=fingerprint(data), reviewer="",
                    route="unknown", axes={k:dict(status="unverified", reason="", evidence=[]) for k in AXES}))
            continue
        path = trial / "review.json"
        review = read(path) if path.exists() else None
        status, axes = decision(data, review)
        rows.append(dict(**job, candidate=plan["candidate"], environment=plan["environment"],
            model="/".join(dict.fromkeys(t["model"] for t in data["turns"])) or "unreported",
            cli=first.get("meta",{}).get("cli_version","unreported"),
            packet_sha256=fingerprint(data), raw_sha256=[t["sha256"] for t in data["turns"]],
            reviewed=bool(review), status=status, integrity=integrity(data), axes=axes, sequence=tool_sequence(data),
            route=review["route"] if review else "unknown"))
    if action == "report":
        result = dict(trials=rows, groups=summarize(rows),
                      planned_groups=summarize(rows, ("host", "environment", "candidate", "case")))
        save(root / "report.json", result)
        return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare","report"))
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    report = process(args.batch, args.action)
    if report:
        print(json.dumps(report["groups"], ensure_ascii=False, indent=2))
