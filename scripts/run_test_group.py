#!/usr/bin/env python3
"""Run a single maintenance group against an explicit candidate wheel."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import signal
from pathlib import Path
import sys
import tempfile
import uuid
import zipfile

from test_groups.single_entry import FIXTURE, run_offline, tree_digest


class Unverified(Exception):
    """A named prerequisite was unavailable before its check could run."""


class Mismatch(Exception):
    pass


class Report:
    def __init__(self, group, client=None):
        self.data = dict(group=group, run_id=uuid.uuid4().hex,
                         started_at=datetime.now(timezone.utc).isoformat(),
                         wheel_sha256=None, skill_sha256=None, ai_versions={}, checks=[])
        self.path = None
        if group in ("cross-ai", "cross-environment"):
            clients = ["codex", "claude-code"] if group == "cross-ai" else ["codex"]
            self.data["ai_versions"] = dict.fromkeys([client] if client else clients)
        self.scenario = "inputs"
        self.step = "load-candidate"

    def save(self):
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n")
            tmp.replace(self.path)

    def record(self, expected, observed, status):
        self.data["checks"].append(dict(scenario=self.scenario, step=self.step,
                                        expected=expected, observed=observed, status=status))
        self.save()

    def check(self, step, expected, observed):
        self.step = step
        if callable(observed):
            observed = observed()
        ok = type(expected) is type(observed) and observed == expected
        self.record(expected, observed, "passed" if ok else "failed")
        if not ok:
            raise Mismatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("single-entry", "cross-ai", "cross-environment", "users-teams"))
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--registry", type=Path, help="Private registry checkout")
    parser.add_argument("--output", type=Path, default=Path(".skills-auditor-local/test-groups"))
    parser.add_argument("--client", choices=("dsh", "cursor-grok"), help="Run one additional cross-ai runtime")
    args = parser.parse_args()
    if args.client and args.group != "cross-ai":
        parser.error("--client requires cross-ai")
    os.umask(0o077)
    report = Report(args.group, args.client)
    folder = args.output.resolve() / report.data["run_id"]
    folder.mkdir(parents=True, exist_ok=False)
    report.path = folder / "receipt.json"
    report.data["status"] = "unverified"
    report.save()
    print(report.path, flush=True)

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        if args.group == "users-teams":
            for scope in ("different-member-same-team", "team-publisher", "cross-team"):
                report.scenario = scope
                for operation in ("view", "use", "edit-project-draft", "publish-team-version"):
                    report.step = operation
                    expected = "denial scenario" if scope == "cross-team" else "role decision"
                    report.record(expected, "permission rules pending", "pending")
        else:
            if not args.wheel or not args.wheel.is_file():
                raise Unverified("candidate wheel unavailable")
            wheel = args.wheel.resolve()
            with zipfile.ZipFile(wheel) as package:
                if "skills_auditor/workspace/dependencies.py" not in package.namelist():
                    raise Unverified("candidate requires PR #48")
                if args.group == "single-entry" and "skills_auditor/protocol_resources.py" not in package.namelist():
                    raise Unverified("candidate requires single-entry resource protocol support")
            report.data["wheel_sha256"] = hashlib.sha256(wheel.read_bytes()).hexdigest()
            sys.path.insert(0, str(wheel))
            if args.group != "cross-environment":
                report.data["skill_sha256"] = tree_digest(FIXTURE)
            registry = args.registry.resolve() if args.registry else None
            if args.group == "single-entry":
                if not registry or not (registry / "release-index.sql").is_file():
                    raise Unverified("release dependency index checkout unavailable")
                sys.path.insert(1, str(registry))
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp).resolve()
                    os.environ["HOME"] = str(root / "home")
                    Path.home().mkdir()
                    run_offline(report, root, registry)
            else:
                if not registry or not (registry / "staging/groups/group_runner.py").is_file():
                    raise Unverified("private staging group runner unavailable")
                sys.path.insert(1, str(registry / "staging/groups"))
                import group_runner
                if args.client and args.client not in getattr(group_runner, "OPTIONAL_AI_CLIENTS", ()):
                    raise Unverified("selected client requires updated private group runner")
                group_runner.run_group(report, wheel, FIXTURE, Unverified)
    except Mismatch:
        pass
    except Unverified as exc:
        report.record("prerequisite available", str(exc), "unverified")
        if args.group == "cross-ai":
            done = {(row["scenario"], row["step"]) for row in report.data["checks"]}
            for client in report.data["ai_versions"]:
                for step in ("directory", "tool-read"):
                    if (client, step) not in done:
                        report.scenario, report.step = client, step
                        report.record("native evidence", "prerequisite unavailable", "unverified")
    except ModuleNotFoundError as exc:
        report.record("installed runtime dependency", exc.name, "unverified")
    except KeyboardInterrupt:
        report.record("completed", "interrupted", "failed")
    except Exception as exc:
        # Exceptions from clients and staging may contain URLs, tokens or raw output.
        report.record("completed", type(exc).__name__, "failed")
    statuses = {r["status"] for r in report.data["checks"]}
    status = next((s for s in ("failed", "unverified", "pending", "passed") if s in statuses), "failed")
    report.data["status"] = status
    report.save()
    print(status)
    return {"passed": 0, "failed": 1, "unverified": 2, "pending": 3}[status]


if __name__ == "__main__":
    sys.exit(main())
