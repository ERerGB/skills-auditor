import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skills_auditor import plugin
from skills_auditor.project_audit import project_audit


class TestPlugin(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="plugin test ")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_native_payloads_and_references(self):
        import re
        for host, hooks in (("codex", True), ("cursor", False), ("claude-code", False)):
            root = self.root / host
            plugin.render(root, host)
            payload = root if host == "cursor" else root / "plugins/skill-trace"
            self.assertEqual((payload / "hooks/hooks.json").is_file(), hooks)
            manuals = sorted((payload / "skills").glob("*/SKILL.md"))
            self.assertEqual(len(manuals), 8)
            for manual in manuals:
                text = manual.read_text()
                self.assertIn(" -I -B -m skills_auditor", text)
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    target = link.split("#")[0]
                    if target and "://" not in target:
                        self.assertTrue((manual.parent / target).is_file(), link)

    def test_rerun_upgrade_and_preserve_modified_install(self):
        target = self.root / "cursor"
        self.assertTrue(plugin.deploy("cursor", target)["changed"])
        self.assertFalse(plugin.deploy("cursor", target)["changed"])
        with patch.object(plugin, "__version__", "candidate-new"):
            self.assertTrue(plugin.deploy("cursor", target)["changed"])
        manual = target / "skills/skill-trace/SKILL.md"
        manual.write_text("locally maintained")
        with self.assertRaisesRegex(ValueError, "Preserving"):
            plugin.deploy("cursor", target)
        self.assertEqual(manual.read_text(), "locally maintained")

    def test_recover_interrupted_rename(self):
        target = self.root / "cursor"
        plugin.deploy("cursor", target)
        target.rename(target.with_name(".cursor.previous"))
        self.assertFalse(plugin.deploy("cursor", target)["changed"])

    def test_foreign_source(self):
        target = self.root / "occupied"
        target.mkdir()
        with self.assertRaisesRegex(ValueError, "unmanaged"):
            plugin.deploy("cursor", target)
        with patch.object(plugin, "native", side_effect=[
            {"marketplaces": [{"name": plugin.MARKET, "root": "/another-market"}]}, {"installed": []}
        ]), self.assertRaisesRegex(ValueError, "another source"):
            plugin.host_state("codex", self.root / "destination")

    def test_partial_native_registration_retries(self):
        target = self.root / "codex"
        missing = {"marketplace_registered": False, "native_registration": "absent",
                   "enabled": None, "native_version": None, "content_matches": False}
        ready = dict(missing, marketplace_registered=True, native_registration="installed",
                     enabled=True, native_version="0.5.0", content_matches=True)
        with patch.object(plugin, "host_state", return_value=missing), patch.object(
                plugin, "native", side_effect=ValueError("interrupted")):
            with self.assertRaisesRegex(ValueError, "interrupted"):
                plugin.deploy("codex", target)
        with patch.object(plugin, "host_state", side_effect=[missing,ready]), patch.object(plugin, "native") as native:
            result = plugin.deploy("codex", target)
            self.assertTrue(result["enabled"])
            self.assertFalse(result["changed"])
            self.assertEqual(native.call_count, 2)

    def skill(self, path, name):
        p = self.root / path / "SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text(f"---\nname: {name}\ndescription: A fixture.\n---\n", encoding="utf-8")
        return p

    def test_distinct_paths_same_bytes_and_aliases(self):
        a = self.skill(".agents/skills/first", "same")
        b = self.skill(".codex/skills/second", "same")
        (b.parent.parent / "alias").symlink_to(a.parent, target_is_directory=True)
        self.skill(".claude/skills/third", "same")
        report = project_audit(self.root, "codex")
        self.assertEqual(report["skill_count"], 2)
        self.assertEqual(report["duplicates"], {"same": sorted([str(a), str(b)])})
        self.assertEqual(report["errors"], [])
        a.write_text(a.read_text() + "different body")
        self.assertEqual(project_audit(self.root, "codex")["duplicates"], report["duplicates"])

    def test_empty_and_child_scope(self):
        self.skill(".cursor/skills/parent-one", "parent")
        self.skill(".cursor/skills/parent-two", "parent")
        child = self.root / "frontend"
        child.mkdir()
        report = project_audit(child, "cursor")
        self.assertEqual(report["scanned_roots"], [])
        self.skill("frontend/.cursor/skills/a", "local")
        self.assertEqual(project_audit(child, "cursor")["duplicates"], {})

    def test_broken_and_unreadable_are_incomplete(self):
        p = self.skill(".agents/skills/sample", "sample")
        (p.parent.parent / "broken").symlink_to(self.root / "gone")
        p.write_text("no frontmatter")
        report = project_audit(self.root, "codex")
        self.assertEqual(len(report["errors"]), 2)
        self.assertEqual(report["skill_count"], 0)
