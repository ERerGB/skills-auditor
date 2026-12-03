"""Repeat native journeys in fresh projects, or index receipts from staging."""
import argparse
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import journey

# (fixture, explicit entry on turn one, distinct child, verbatim prompts)
CASES = {name: (name, name != "bare", False,
                [journey.HISTORY, journey.FOLLOWUP] if name == "transition" else [journey.QUESTION])
         for name in journey.SCENARIOS}
CASES.update({
    "paraphrase": ("bare", False, False, ["帮我看看项目里的技能有没有重名的。"]),
    "bare-distinct": ("bare", False, True, [journey.QUESTION]),
    "bare-empty": ("empty", False, False, [journey.QUESTION]),
    "bare-transition": ("transition", False, False, [journey.HISTORY, journey.FOLLOWUP]),
})


def read(path):
    return json.loads(path.read_text())


def plan(args, repetitions):
    if repetitions < 2:
        raise ValueError("a batch requires at least two independent repetitions")
    hosts = [args.host] if isinstance(args.host, str) else args.host
    if len(hosts) != len(set(hosts)) or len(args.case) != len(set(args.case)):
        raise ValueError("duplicate host or case")
    jobs = [dict(id=f"{host}-{case}-{index:03}", host=host, case=case, repeat=index)
            for index in range(1, repetitions + 1) for host in hosts for case in args.case]
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    journey.save(args.output / "plan.json", dict(version=1, environment=args.environment,
                 candidate=args.sha256, jobs=jobs))
    return jobs


def local(args):
    journey.verify_candidate(args.wheel, args.runtime, args.sha256)
    jobs = plan(args, args.repeat)
    for job in jobs:
        scenario, explicit, distinct, prompts = CASES[job["case"]]
        output = args.output / job["id"]
        cwd = journey.fixture(output, args.host, scenario, distinct_child=distinct)
        options = SimpleNamespace(host=args.host, scenario=scenario, cli=args.cli,
                                  runtime=args.runtime, timeout=args.timeout, output=output)
        try:
            journey.run_client(options, cwd, prompts=prompts, explicit=explicit,
                               candidate=args.sha256, hook_events=args.hook_events)
        except (OSError, subprocess.SubprocessError) as exc:
            journey.save(output / "stop.json", {"step": "client", "error": str(exc)})
        print(job["id"], flush=True)


def cloud(args):
    sources = [p.resolve(strict=True) for p in args.sources]
    if len(sources) != len(set(sources)):
        raise ValueError("supply distinct controller run directories")
    for job in plan(args, len(sources)):
        source = sources[job["repeat"] - 1] / (job["host"] + "-" + args.side)
        trial = args.output / job["id"]
        trial.mkdir()
        setup = source / "setup.json"
        case = source / (job["case"] + ".json")
        if not setup.exists() or not case.exists():
            journey.save(trial / "stop.json", {"step": "missing staging receipt"})
            continue
        deploy = read(setup)
        if not deploy.get("ready") or deploy.get("wheel") != args.sha256:
            journey.save(trial / "stop.json", {"step": "candidate setup unverified"})
            continue
        receipt = read(case)
        if not receipt.get("turns") or "expected" not in receipt:
            journey.save(trial / "stop.json", {"step": "case receipt incomplete"})
            continue
        if any(t.get("meta", {}).get("host") != job["host"] for t in receipt["turns"]):
            raise ValueError(f"{job['id']}: staging host differs from plan")
        journey.save(trial / "origin.json", {"controller_run": source.parent.name, "side": args.side})
        journey.save(trial / "setup.json", deploy)
        journey.save(trial / "expected.json", receipt["expected"])
        journey.save(trial / "cloud.json", receipt)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("run", "import-cloud"):
        p = actions.add_parser(action)
        p.add_argument("output", type=Path)
        p.add_argument("--environment", required=True, help="fixed comparison profile, including A/B fixture")
        p.add_argument("--host", required=True, choices=journey.ROOTS, action="store" if action=="run" else "append")
        p.add_argument("--case", action="append", choices=CASES if action=="run" else journey.SCENARIOS, required=True)
        p.add_argument("--sha256", required=True, help="expected wheel SHA-256")
        if action == "run":
            p.add_argument("--repeat", type=int, default=3)
            p.add_argument("--wheel", type=Path, required=True)
            p.add_argument("--runtime", type=Path, required=True)
            p.add_argument("--cli", required=True)
            p.add_argument("--timeout", type=int, default=240)
            p.add_argument("--hook-events", action="store_true", help="Claude versions supporting --include-hook-events")
        else:
            p.add_argument("--side", choices=("A", "B"), required=True)
            p.add_argument("sources", type=Path, nargs="+", help="one staging controller run directory per repeat")
    args = parser.parse_args()
    if len(args.sha256) != 64 or any(c not in "0123456789abcdef" for c in args.sha256):
        parser.error("expected lowercase SHA-256")
    args.output = args.output.resolve()
    if args.action == "run":
        args.runtime = args.runtime.absolute()  # preserve venv interpreter symlink
        if os.path.dirname(args.cli):
            args.cli = os.path.abspath(args.cli)
        local(args)
    else:
        cloud(args)


if __name__ == "__main__":
    main()
