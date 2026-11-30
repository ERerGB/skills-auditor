import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skills_auditor.lifecycle.common import LifecycleError
from skills_auditor.workspace.common import PREFIX
from skills_auditor.workspace.node import Node
from skills_auditor.workspace.service import WorkspaceService


class WorkspaceFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        home_patch = patch("pathlib.Path.home", return_value=self.home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        self.service = WorkspaceService(self.root / "controller")
        self.registry = self.service.registry
        self.environment = {"provider": "local", "generation": "one", "state_dir": str(self.root / "node")}
        self.registry.put("environments", "local", self.environment)
        self.source = self.root / "source"
        self.write_package(self.source, "H1")
        self.binding = {"root": str(self.source), "kind": "local", "include": ["skills", "helper"],
                        "entries": {"alpha": "skills/alpha"}, "platforms": ["codex", "cursor", "claude-code"]}
        self.registry.put("sources", "shared", self.binding)
        self.one = self.root / "one"
        self.two = self.root / "two"
        for name, path in (("one", self.one), ("two", self.two)):
            path.mkdir()
            self.write_declaration(path)
            self.service.register(name, "local", path, path / "skills-auditor.workspace.json")

    def write_package(self, root, body):
        (root / "skills/alpha").mkdir(parents=True)
        (root / "skills/alpha/SKILL.md").write_text("---\nname: alpha\ndescription: fixture\n---\nRead ../../helper\n")
        (root / "helper").write_text(body)

    def write_declaration(self, path, **extra):
        value = {"schema_version": PREFIX + "declaration/v1", "baseline": ["shared"], **extra}
        (path / "skills-auditor.workspace.json").write_text(json.dumps(value))

    def apply(self, plan):
        return self.service.apply(plan, approve_plan_id=plan["plan_id"])


class TestWorkspaceService(WorkspaceFixture):
    def test_cursor_shared_discovery_migrates_reviewed_entry_and_retains_old_version(self):
        self.write_declaration(self.one, platforms=["codex"])
        install = self.service.plan(["one"])
        first = install["targets"][0]["plan"]["children"][0]["plan"]
        self.assertEqual(self.apply(install)["status"], "completed")
        root = self.one / ".agents/skills"
        target = root / "alpha"
        canonical = target.resolve()
        self.write_declaration(self.one, platforms=["codex"], cursor_shared_discovery=True)
        migration = self.service.plan(["one"])
        migrated = migration["targets"][0]["plan"]["children"][0]["plan"]
        self.assertEqual(migrated["installation_id"], first["installation_id"])
        self.assertEqual(migrated["version"]["version_id"], first["version"]["version_id"])
        self.assertEqual(target.resolve(), canonical)
        self.assertEqual(self.apply(migration)["status"], "completed")
        local = target.resolve(strict=True)
        self.assertTrue(local.is_relative_to(root))
        self.assertEqual(self.service.plan(["one"])["summary"]["changes"], 0)
        self.assertEqual((local.parent.parent / "helper").read_text(), "H1")

        (self.source / "helper").write_text("updated template")
        update = self.service.plan(["one"])
        self.assertEqual(self.apply(update)["status"], "completed")
        self.assertNotEqual(target.resolve(), local)
        self.assertEqual(self.apply(self.service.rollback(update))["status"], "completed")
        self.assertEqual(target.resolve(), local)
        self.write_declaration(self.one, platforms=["codex"], cursor_shared_discovery=True, overrides={"alpha": None})
        self.assertEqual(self.apply(self.service.plan(["one"]))["status"], "completed")
        self.assertFalse(target.is_symlink())
        self.assertFalse((self.two / ".agents/skills/alpha").exists())

    def test_cursor_detects_local_snapshot_damage_even_when_canonical_tree_is_healthy(self):
        self.write_declaration(self.one, platforms=["cursor"])
        plan = self.service.plan(["one"])
        original = Path(plan["targets"][0]["plan"]["children"][0]["plan"]["version"]["snapshot"]["path"])
        self.assertEqual(self.apply(plan)["status"], "completed")
        active = self.one / ".cursor/skills/alpha/SKILL.md"
        content = active.read_bytes()
        active.chmod(0o644)
        active.write_text("modified")
        self.assertEqual((original / "skills/alpha/SKILL.md").read_bytes(), content)
        self.assertFalse(self.service.verify(["one"])["valid"])
        self.assertEqual(self.service.plan(["one"])["status"], "blocked")

    def test_cursor_refuses_redirected_snapshot_store(self):
        self.write_declaration(self.one, platforms=["cursor"])
        root = self.one / ".cursor/skills"
        other = self.root / "other-store"
        other.mkdir()
        (root / ".skills-auditor-local").symlink_to(other)
        plan = self.service.plan(["one"])
        result = self.apply(plan)
        self.assertNotEqual(result["status"], "completed")
        self.assertFalse((root / "alpha").is_symlink())
        self.assertEqual(list(other.iterdir()), [])

    def test_two_workspaces_three_platforms_immutable_updates_and_rollback(self):
        plan = self.service.plan()
        self.assertEqual(plan["status"], "planned", plan)
        self.assertEqual(plan["summary"]["changes"], 6)
        self.assertFalse((self.one / ".agents/skills/alpha").exists())
        self.assertEqual(self.apply(plan)["status"], "completed")
        first = (self.one / ".agents/skills/alpha").resolve()
        self.assertEqual((first.parent.parent / "helper").read_text(), "H1")
        self.assertEqual((self.two / ".claude/skills/alpha").resolve(), first)
        self.assertTrue(self.service.verify()["valid"])
        self.assertEqual(self.service.plan()["summary"]["changes"], 0)
        (self.source / "helper").write_text("H2")
        self.assertEqual((first.parent.parent / "helper").read_text(), "H1")
        update = self.service.plan()
        self.assertEqual(self.apply(update)["status"], "completed")
        self.assertEqual(((self.one / ".agents/skills/alpha").resolve().parent.parent / "helper").read_text(), "H2")
        inverse = self.service.rollback(update)
        self.assertEqual(self.apply(inverse)["status"], "completed")
        self.assertEqual((self.one / ".agents/skills/alpha").resolve(), first)

    def test_explicit_project_override_isolated_from_shared_baseline(self):
        other = self.root / "other"
        self.write_package(other, "project exception")
        self.registry.put("sources", "project", dict(self.binding, root=str(other)))
        self.write_declaration(self.two, overrides={"alpha": {"source": "project", "entry": "skills/alpha"}})
        plan = self.service.plan()
        self.assertEqual(self.apply(plan)["status"], "completed")
        self.assertNotEqual((self.one / ".agents/skills/alpha").resolve(), (self.two / ".agents/skills/alpha").resolve())
        self.assertEqual(((self.two / ".agents/skills/alpha").resolve().parent.parent / "helper").read_text(), "project exception")
        self.assertEqual(self.service.plan()["summary"]["changes"], 0)

    def test_source_declaration_and_environment_drift_stop_before_effects(self):
        plan = self.service.plan()
        with self.assertRaises(LifecycleError):
            self.service.apply(plan, approve_plan_id="wrong")
        (self.source / "helper").write_text("H2")
        with self.assertRaises(LifecycleError) as caught:
            self.apply(plan)
        self.assertEqual(caught.exception.code, "workspace_stale")
        self.assertFalse((self.one / ".agents/skills/alpha").exists())
        plan = self.service.plan()
        self.write_declaration(self.one, overrides={"alpha": None})
        with self.assertRaises(LifecycleError):
            self.apply(plan)
        plan = self.service.plan()
        self.registry.put("environments", "local", dict(self.environment, generation="two"))
        with self.assertRaises(LifecycleError):
            self.apply(plan)
        self.assertEqual(self.service.status()["environments"]["local"]["status"], "unknown")

    def test_native_conflicts_and_foreign_entries_block_without_overwrite(self):
        native = self.one / ".agents/skills/alpha"
        native.mkdir()
        (native / "SKILL.md").write_text("---\nname: alpha\ndescription: native\n---\n")
        plan = self.service.plan()
        self.assertEqual(plan["status"], "blocked")
        with self.assertRaises(LifecycleError):
            self.apply(plan)
        self.assertTrue(native.is_dir() and not native.is_symlink())

    def test_partial_failure_requires_explicit_recovery_without_repeating_effects(self):
        plan = self.service.plan()
        original = Node._execute
        calls = []
        def fail_one(node, node_plan, journal, path, manager):
            calls.append(node_plan["workspace"])
            if node_plan["workspace"] == "two":
                raise LifecycleError("fixture_failure", "injected failure before execution")
            return original(node, node_plan, journal, path, manager)
        with patch.object(Node, "_execute", fail_one):
            result = self.apply(plan)
        self.assertEqual(result["status"], "partial")
        first = (self.one / ".agents/skills/alpha").lstat().st_ino
        with self.assertRaises(LifecycleError) as caught:
            self.apply(plan)
        self.assertEqual(caught.exception.code, "workspace_recovery_required")
        recovered = self.service.recover(plan, mode="resume", approve_plan_id=plan["plan_id"])
        self.assertEqual(recovered["status"], "completed", recovered)
        self.assertEqual((self.one / ".agents/skills/alpha").lstat().st_ino, first)
        self.assertTrue(self.service.verify()["valid"])


class TestCatalogPlan(WorkspaceFixture):
    def test_pinned_baseline_and_live_project_override_are_checked_independently(self):
        from skills_auditor.workspace.common import seal
        from skills_auditor.workspace.sources import capture
        release = seal({"schema_version": PREFIX + "release/v1", "sources": {"shared": capture(self.binding)}}, "release_id")
        project = self.root / "override"
        self.write_package(project, "exception")
        self.registry.put("sources", "override", {**self.binding, "root": str(project)})
        self.write_declaration(self.two, overrides={"alpha": {"source": "override", "entry": "skills/alpha"}})
        consent = {"workspace": "test"}
        options = {"catalog_release": release, "catalog_selected": {}, "catalog_consent": consent}
        plan = self.service.plan(["two"], catalog_digest="a" * 64, **options)
        self.assertEqual(plan["status"], "planned")
        self.assertEqual(plan["live_overrides"], ["override"])
        (project / "helper").write_text("changed")
        with patch("skills_auditor.workspace.directory.recheck"), self.assertRaisesRegex(LifecycleError, "changed after review"):
            self.apply(plan)
        self.write_declaration(self.two, baseline=["unpublished"])
        with self.assertRaisesRegex(LifecycleError, "absent"):
            self.service.plan(["two"], **options)

    @patch("skills_auditor.workspace.directory.recheck")
    def test_unsubscribed_installation_can_activate_a_reviewed_project_source(self, _recheck):
        from skills_auditor.workspace.common import seal
        from skills_auditor.workspace.sources import capture

        release = seal({"schema_version": PREFIX + "release/v1", "sources": {"shared": capture(self.binding)}}, "release_id")
        skill_id = "70ad1646-8528-42e4-b806-a852ba3d3dd5"
        options = dict(catalog_release=release, catalog_digest="a" * 64, catalog_consent={"workspace": "test"})
        choice = {"alpha": skill_id}

        def plan():
            return self.service.plan(["one"], catalog_selected=choice, **options)

        self.write_declaration(self.one, platforms=["codex"])
        published = plan()
        published_core = published["targets"][0]["plan"]["children"][0]["plan"]
        self.assertEqual(self.apply(published)["status"], "completed")
        choice.clear()
        self.assertEqual(self.apply(plan())["status"], "completed")
        target = self.one / ".agents/skills/alpha"
        self.assertFalse(target.is_symlink())

        draft = self.root / "draft"
        self.write_package(draft, "first draft")
        self.registry.put("sources", "draft", {**self.binding, "root": str(draft)})
        self.write_declaration(self.one, platforms=["codex"], skill_ids={"alpha": skill_id},
                               overrides={"alpha": {"source": "draft", "entry": "skills/alpha"}})
        stale = plan()
        (draft / "helper").write_text("revised draft")
        with self.assertRaisesRegex(LifecycleError, "changed after review"):
            self.apply(stale)
        self.assertFalse(target.is_symlink())

        reviewed = plan()
        core = reviewed["targets"][0]["plan"]["children"][0]["plan"]
        self.assertEqual(core["operation"], "enable-from-source")
        self.assertEqual(core["installation_id"], published_core["installation_id"])
        self.assertEqual(core["before"]["version_id"], published_core["version"]["version_id"])
        self.assertEqual(core["version"]["skill_id"], skill_id)
        self.assertEqual(core["steps"][0]["before"], {"kind": "missing"})
        self.assertEqual(len(core["steps"]), 1)
        self.assertEqual(self.apply(reviewed)["status"], "completed")
        self.assertEqual((target.resolve().parent.parent / "helper").read_text(), "revised draft")
        self.assertEqual(plan()["summary"]["changes"], 0)
        self.assertFalse((self.two / ".agents/skills/alpha").is_symlink())
