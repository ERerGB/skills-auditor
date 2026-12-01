import contextlib
import io
import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from skills_auditor.lifecycle.common import LifecycleError
from skills_auditor.workspace import catalog, directory
from skills_auditor.workspace.common import PREFIX, seal
from skills_auditor.workspace.dependencies import MANIFEST
from skills_auditor.workspace.sources import capture
from tests.test_workspace_service import WorkspaceFixture


class ReimbursementPreflight(WorkspaceFixture):
    def setUp(self):
        super().setUp()
        names = ["expense-review", "invoice-check", "receipt-review"]
        self.ids = {name: str(uuid4()) for name in names}
        entries = {name: "skills/" + name for name in names}
        for name, entry in entries.items():
            folder = self.source / entry
            folder.mkdir()
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: SOP\n---\n[reading](unlisted.md)\n")
        self.binding = dict(self.binding, entries=entries)
        self.registry.put("sources", "shared", self.binding)
        self.files = {"expense-template": "template.txt"}
        for project in (self.one, self.two):
            self.write_declaration(project, skill_ids=self.ids, platforms=["codex"], dependency_files=self.files)
        self.declare("expense-review", [
            self.edge("核对票据", "skill", self.ids["invoice-check"]),
            self.edge("填写报销单", "project-file", "expense-template"),
            self.edge("选读", "file", "faq.md", False)])
        self.declare("invoice-check", [self.edge("复核收据", "skill", self.ids["receipt-review"])])
        self.declare("receipt-review", [self.edge("退回复核", "skill", self.ids["invoice-check"])])
        (self.one / "template.txt").write_text("ready")

    @staticmethod
    def edge(step, kind, target, required=True):
        return dict(step=step, kind=kind, target=target, required=required)

    def declare(self, name, rows):
        path = self.source / "skills" / name / MANIFEST
        path.write_text(json.dumps({"schema_version": "skills-auditor-dependencies/v1", "dependencies": rows}))

    def test_plan_apply_isolation_cycle_and_optional(self):
        plan = self.service.plan(["two"])
        self.assertEqual(plan["status"], "blocked")
        findings = plan["targets"][0]["plan"]["findings"]
        self.assertEqual([(f["step"], f["status"]) for f in findings], [("填写报销单", "missing")])
        plan = self.service.plan(["one"])
        rows = plan["targets"][0]["plan"]["dependencies"]
        self.assertEqual([r["status"] for r in rows if not r["required"]], ["missing"])
        self.assertEqual(len([r for r in rows if r["kind"] == "skill" and "source_sha256" in r]), 3)
        self.assertEqual(self.apply(plan)["status"], "completed")
        noop = self.service.plan(["one"])
        self.assertEqual(self.apply(noop)["status"], "completed")
        self.assertFalse((self.two / ".agents/skills/invoice-check").exists())

    def test_resource_disappears_between_selection_and_install_and_resume(self):
        plan = self.service.plan(["one"])
        (self.one / "template.txt").unlink()
        result = self.apply(plan)
        self.assertEqual(result["status"], "partial", result)
        self.assertFalse((self.one / ".agents/skills/expense-review").exists())
        resume = self.service.recover(plan, mode="resume", approve_plan_id=plan["plan_id"])
        self.assertNotEqual(resume["status"], "completed")
        (self.one / "template.txt").write_text("restored")
        self.assertEqual(self.service.recover(plan, mode="resume", approve_plan_id=plan["plan_id"])["status"], "completed")

    def test_missing_unbound_unreadable_and_plain_links(self):
        self.declare("invoice-check", [self.edge("验真规则", "file", "rules.md"),
            self.edge("本项目凭证", "project-file", "absent")])
        (self.one / "template.txt").unlink()
        (self.one / "template.txt").symlink_to(self.source / "helper")
        checks = self.service.plan(["one"])["targets"][0]["plan"]["findings"]
        self.assertEqual({(r["step"], r["status"]) for r in checks},
                         {("验真规则", "missing"), ("本项目凭证", "unbound"), ("填写报销单", "unreadable")})
        self.declare("invoice-check", [self.edge("bad", "file", "../other")])
        self.assertEqual(self.service.plan(["one"])["status"], "blocked")

    def interactive(self, answers, command="select", project="one"):
        release = seal({"schema_version": PREFIX+"release/v1", "sources": {"shared": capture(self.binding)}}, "release_id")
        rows = [dict(name=n, entry_name=n, skill_id=k, subscribed=False) for n,k in self.ids.items()]
        directory_data = dict(workspace="team", environment=str(uuid4()), digest="a"*64, skills=rows)
        bundle = {"release": release, "items": {n: {"disposition":"available"} for n in self.ids}}
        args = SimpleNamespace(catalog_command=command, pin=None, project=project, profile=self.root/"profile",
                               skill_id=self.ids["expense-review"])
        writes = []
        def subscribe(profile, key, enabled):
            writes.append(key)
            return {"skill_id": key, "subscribed": enabled}
        with patch.object(directory, "listing", return_value=directory_data), patch.object(catalog, "resolve", return_value=(bundle, {})), patch.object(directory, "set_subscription", side_effect=subscribe), patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
            result = directory.run(args, {"workspace":"team", "token":"fixture", "origin":"example"}, self.service)
        return result,writes

    def test_selection_can_decline_or_confirm_transitive_skills(self):
        result, writes = self.interactive(["1", "y", "n"])
        self.assertEqual((result["status"], writes), ("unchanged", []))
        result, writes = self.interactive(["1", "y", "y"])
        self.assertTrue(result["subscribed"])
        self.assertEqual(set(writes), set(self.ids.values()))
        self.assertEqual(writes[-1], self.ids["expense-review"])
        self.assertFalse((self.one / ".agents/skills/expense-review").exists())
        self.assertFalse((self.registry.root / "plans").exists() and list((self.registry.root / "plans").iterdir()))

    def test_project_exclusion_blocks_selection(self):
        self.write_declaration(self.one, skill_ids=self.ids, platforms=["codex"], dependency_files=self.files,
                               overrides={"invoice-check": None})
        with self.assertRaises(LifecycleError) as caught:
            self.interactive(["1", "y"])
        self.assertEqual(caught.exception.code, "catalog_preflight")

    def test_scripted_subscribe_reports_missing_uuid_without_a_prompt(self):
        with self.assertRaises(LifecycleError) as caught:
            self.interactive([], command="subscribe")
        self.assertEqual(caught.exception.details["required_skill_ids"], [self.ids["invoice-check"]])

    def test_shared_dependency_is_reported_for_each_step_and_checked_once(self):
        self.declare("expense-review", [self.edge("审核", "skill", self.ids["invoice-check"]),
                                       self.edge("复查", "skill", self.ids["invoice-check"])])
        plan = self.service.plan(["one"])
        rows = plan["targets"][0]["plan"]["dependencies"]
        self.assertEqual([r["step"] for r in rows if r["skill"] == "expense-review"], ["审核", "复查"])
        self.assertEqual(sum(r["step"] == "复核收据" for r in rows), 1)
        self.assertEqual(plan["status"], "planned")

    def test_old_style_skill_without_manifest_keeps_markdown_advisory(self):
        for name in self.ids:
            (self.source / "skills" / name / MANIFEST).unlink()
        plan = self.service.plan(["one"])
        self.assertEqual(plan["targets"][0]["plan"]["dependencies"], [])
        self.assertEqual(self.apply(plan)["status"], "completed")
