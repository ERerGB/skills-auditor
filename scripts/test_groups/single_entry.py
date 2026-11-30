"""Exercise the release gate and project installation on the same retained packets."""
from contextlib import closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
from uuid import UUID

FIXTURE = Path(__file__).with_name("fixture")
NAMES = ("expense-review", "invoice-check")
IDS = {name: str(UUID(int=i)) for i, name in enumerate(NAMES, 1)}
MANIFEST = "expense-review/skills-auditor.dependencies.json"
TEMPLATE = "expense-review/assets/expense.txt"


def tree_digest(root):
    entries = [(p.relative_to(root).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest())
               for p in sorted(root.rglob("*")) if p.is_file()]
    return hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()


def candidate(source, names):
    from skills_auditor.workspace.common import PREFIX, seal
    from skills_auditor.workspace.sources import capture

    git = ["git", "-c", "core.hooksPath=/dev/null", "-C", str(source)]
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_AUTHOR_DATE="2000-01-01T00:00:00Z", GIT_COMMITTER_DATE="2000-01-01T00:00:00Z")
    subprocess.run([*git, "add", "-A"], env=env, check=True)
    subprocess.run([*git, "-c", "user.name=Fixture", "-c", "user.email=qa@example.invalid",
                    "commit", "-qm", "Expense fixture", "--allow-empty"], env=env, check=True)
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    packet = capture(dict(kind="git", root=str(source), commit=commit, include=list(names),
                          repository="https://github.com/example/expenses", platforms=["codex", "claude-code"],
                          entries={n: n for n in names}))
    release = seal(dict(schema_version=PREFIX + "release/v1", sources={"forms": packet}), "release_id")
    return dict(schema="skills-auditor-catalog/v1", workspace="expenses", release=release,
                items={n: dict(source="forms", disposition="available") for n in names},
                attestation=dict(names=len(names), review_sha256=tree_digest(FIXTURE), entry_validator="fixture"))


def run_offline(report, root, registry):
    from registration import bind_release, registration
    from prepare import stage, promote
    from skills_auditor.workspace.common import PREFIX
    from skills_auditor.workspace.service import WorkspaceService

    source = root / "candidate"
    shutil.copytree(FIXTURE, source)
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        for schema in ("schema.sql", "directory.sql", "release-index.sql"):
            db.executescript((registry / schema).read_text())

        def execute(statements):
            with db:
                for statement in statements:
                    db.execute(statement)

        for name, uid in IDS.items():
            execute(registration("expenses", uid, name))
        report.scenario, report.step = "release", "stage-original"
        original = candidate(source, NAMES)
        old, sql = stage(original)
        execute(sql + bind_release(original, IDS) + [promote("expenses", old, 0)])
        report.data["original_release_sha256"] = old
        # Recompute from the same immutable packet against the already sealed graph.
        execute(bind_release(original, IDS))
        nodes = db.execute("SELECT entry_name,skill_id FROM release_entries WHERE digest=?", (old,))
        report.check("nodes", IDS, dict(nodes))
        edges = db.execute("SELECT step,kind,target,required,status FROM release_edges "
                           "WHERE digest=? AND skill_id=?", (old, IDS["expense-review"]))
        report.check("edges", {
            "填写报销单": ["file", TEMPLATE, 1, "ready"],
            "核对发票": ["skill", IDS["invoice-check"], 1, "ready"],
            "检查报销制度": ["project-file", "policy", 1, "check-in-project"],
            "选读说明": ["file", "expense-review/faq.txt", 0, "missing"],
        }, {step: facts for step, *facts in edges})

        template = source / TEMPLATE
        template.unlink()
        for name, entries, kind, step in (("missing-template", NAMES, "file", "填写报销单"),
                                           ("missing-child", NAMES[:1], "skill", "核对发票")):
            report.scenario, report.step = name, "stage-candidate"
            if kind == "skill":
                shutil.copyfile(FIXTURE / TEMPLATE, template)
            broken = candidate(source, entries)
            pin, sql = stage(broken)
            execute(sql)
            try:
                bind_release(broken, {n: IDS[n] for n in entries})
                rejected = False
            except ValueError as exc:
                rejected = f"step {step}: required {kind}" in str(exc)
            report.check("bind-rejects-required-dependency", True, rejected)
            try:
                execute([promote("expenses", pin, 1)])
                blocked = False
            except sqlite3.IntegrityError as exc:
                blocked = "not been checked" in str(exc)
            report.check("promotion-blocked", True, blocked)

        report.scenario, report.step = "history", "stage-replacement"
        template.unlink()
        manifest = source / MANIFEST
        spec = json.loads(manifest.read_text())
        spec["dependencies"] = [d for d in spec["dependencies"] if d["target"] != "assets/expense.txt"]
        manifest.write_text(json.dumps(spec))
        new_entry = source / "expense-review/SKILL.md"
        frontmatter, _, _ = new_entry.read_text().rpartition("---\n")
        new_entry.write_text(frontmatter + "---\n核对发票编号。\n")
        updated = candidate(source, NAMES)
        new, sql = stage(updated)
        report.data["updated_release_sha256"] = new
        execute(sql + bind_release(updated, IDS) + [promote("expenses", new, 1)])
        report.check("reverse-template-lookup", [[old, IDS[NAMES[0]]]], [list(row) for row in db.execute(
            "SELECT digest,skill_id FROM release_edges WHERE workspace=? AND kind=? AND scope=? AND target=?",
            ("expenses", "file", "forms", TEMPLATE))])

        report.scenario, report.step = "project", "register"
        project = root / "project"
        project.mkdir()
        declaration = project / "declaration.json"
        declaration.write_text(json.dumps(dict(schema_version=PREFIX + "declaration/v1", baseline=["forms"],
                                               platforms=["codex"], skill_ids=IDS, dependency_files={"policy":"policy.txt"})))
        service = WorkspaceService(root / "control")
        service.registry.put("environments", "local", dict(provider="local", generation="one", state_dir=str(root / "node")))
        service.register("project", "local", project, declaration)

        def plan(bundle):
            return service.plan(["project"], release=bundle["release"])

        def apply(bundle):
            planned = plan(bundle)
            return service.apply(planned, approve_plan_id=planned["plan_id"])["status"]

        def missing(bundle):
            planned = plan(bundle)
            return [planned["status"], [r["step"] for r in planned["targets"][0]["plan"]["findings"]]]

        policy = project / "policy.txt"
        report.check("install-without-policy", ["blocked", ["检查报销制度"]], lambda: missing(original))
        policy.write_text("Synthetic reimbursement policy")
        report.check("install-original", "completed", lambda: apply(original))
        report.check("install-replacement", "completed", lambda: apply(updated))
        policy.unlink()
        report.step = "resolve-promoted-version"
        execute([promote("expenses", old, 2)])
        pointer, = db.execute("SELECT digest FROM promotions WHERE workspace=? "
                              "ORDER BY generation DESC LIMIT 1", ("expenses",)).fetchone()
        chunks = db.execute("SELECT body FROM chunks WHERE workspace=? AND digest=? ORDER BY part",
                            ("expenses", pointer))
        wire = b"".join(chunk for chunk, in chunks)
        report.check("resolve-promoted-version", [old, old], [pointer, hashlib.sha256(wire).hexdigest()])
        restored = json.loads(gzip.decompress(wire))
        report.check("restore-without-current-policy", ["blocked", ["检查报销制度"]], lambda: missing(restored))
        active = project / ".agents/skills/expense-review/SKILL.md"
        report.check("replacement-still-active", True, new_entry.read_bytes() == active.read_bytes())
        policy.write_text("Current synthetic policy")
        report.check("restore-with-current-policy", "completed", lambda: apply(restored))
        report.check("restored-template", (FIXTURE / TEMPLATE).read_text(), (active.parent / "assets/expense.txt").read_text())
        check_resource_protocols(report, root, active)


def check_resource_protocols(report, root, installed):
    from skills_auditor.protocol_resources import inspect_resources

    hosts = ("codex", "cursor", "dsh", "grok-build")
    target = "assets/expense.txt"
    for host in hosts:
        report.scenario, report.step = host, "inspect-restored-entry"
        facts = inspect_resources(installed, host)
        report.check("restored-entry-template", [[target, "file", "references"]],
                     [[r["target"], r["status"], r["relation"]] for r in facts["resources"]])

    # Keep the pinned release fixture identical across the three maintenance groups.
    folder = root / "host-rules" / "expense-review"
    report.scenario, report.step = "project-copy", "prepare-variant"
    (folder / "assets").mkdir(parents=True)
    entry = folder / "SKILL.md"
    entry.write_text(installed.read_text().replace("name: expense-review\n", (
        'name: expense-review\npaths: ["claims/**"]\nuser-invocable: false\n')))
    (folder / "agents").mkdir()
    (folder / "assets/icon.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    (folder / "agents/openai.yaml").write_text(
        "interface:\n  icon_small: ./assets/icon.svg\npolicy:\n  allow_implicit_invocation: false\n"
        "dependencies:\n  tools:\n    - type: mcp\n      value: expense-docs\n")
    expected = {
        "codex": dict(model=False, user=True, scope=[], tools=["expense-docs"], icons=["file"]),
        "cursor": dict(model=True, user=True, scope=["claims/**"], tools=[], icons=[]),
        "dsh": dict(model=True, user=False, scope=[], tools=[], icons=[]),
        "grok-build": dict(model=False, user=False, scope=["claims/**"], tools=[], icons=[]),
    }
    for host in hosts:
        report.scenario, report.step = host, "inspect-project-copy"
        facts = inspect_resources(entry, host)
        report.check("missing-template", ["missing"], [r["status"] for r in facts["resources"] if r["target"] == target])
        report.check("project-resource-rules", expected[host], {
            **facts["invocation"], "scope": facts["file_scope"], "tools": [t["value"] for t in facts["tools"]],
            "icons": [r["status"] for r in facts["resources"] if r["relation"] == "ui-asset"],
        })

    report.scenario, report.step = "dsh-provider", "inspect-definition"
    definition = root / "definition.json"
    for kind, key, value in (("url", "url", "https://example.invalid/forms/"),
                             ("opaque", "description", "expense archive")):
        definition.write_text(json.dumps({
            "name": "expense-review", "content": entry.read_text().split("---\n", 2)[2],
            "invocation": {"modelInvocable": True, "userInvocable": True},
            "resourceBase": {"kind": kind, key: value},
        }))
        facts = inspect_resources(definition, "dsh-definition")
        report.check(kind + "-template", [{"kind": kind, "value": value}, target, "declared"],
                     [facts["resource_base"], facts["resources"][0]["target"], facts["resources"][0]["status"]])
