import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

from skills_auditor import claude_project_prompt, plugin
from skills_auditor.project_audit import project_audit


class TestPlugin(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="plugin test ")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_native_payloads_and_references(self):
        import re
        for host, hooks in (("codex", True), ("cursor", False), ("claude-code", True)):
            root = self.root / host
            version = plugin.render(root, host)
            self.assertEqual(version, "0.5.2" if host == "claude-code" else "0.5.0")
            payload = root if host == "cursor" else root / "plugins/skill-trace"
            self.assertEqual((payload / "hooks/hooks.json").is_file(), hooks)
            entry = (payload / "skills/skill-trace/SKILL.md").read_text()
            metadata = yaml.safe_load(entry.split("---", 2)[1])
            if host == "claude-code":
                hooks = json.loads((payload / "hooks/hooks.json").read_text())["hooks"]
                self.assertEqual(hooks, {"UserPromptSubmit": [{"hooks": [{
                    "type": "command", "command": sys.executable,
                    "args": ["-I", "-B", "-m", "skills_auditor.claude_project_prompt"],
                }]}]})
                self.assertIn("同名技能", metadata["when_to_use"])
                self.assertIn("session’s starting directory", metadata["when_to_use"])
                self.assertFalse(metadata.get("disable-model-invocation", False))
            else:
                self.assertNotIn("when_to_use", metadata)
            manuals = sorted((payload / "skills").glob("*/SKILL.md"))
            self.assertEqual(len(manuals), 8)
            for manual in manuals:
                text = manual.read_text()
                self.assertIn(" -I -B -m skills_auditor", text)
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    target = link.split("#")[0]
                    if target and "://" not in target:
                        self.assertTrue((manual.parent / target).is_file(), link)

    def test_claude_prompt_routes_only_standalone_project_duplicate_questions(self):
        event = {"hook_event_name": "UserPromptSubmit", "cwd": "/not-a-command"}
        for text in ("看看这个项目里有没有同名技能", "那这个项目里有没有同名技能？",
                     "帮我查查当前目录下有没有名字重复的技能。", "这个项目里有无重名的技能？",
                     "Does this project have duplicate skill names?",
                     "Are there any duplicate skill names in the current directory?"):
            with self.subTest(prompt=text), patch.object(sys, "executable", "/env path/python"):
                output = claude_project_prompt.prompt_context(dict(event, prompt=text))
                self.assertEqual(output["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
                context = output["hookSpecificOutput"]["additionalContext"]
                self.assertIn("'/env path/python' -I -B -m skills_auditor plugin audit "
                              "--host claude-code --project .", context)
                self.assertNotIn(event["cwd"], context)
                self.assertNotIn(text, context)
        for text in ("刚才读取了哪些技能？", "看看父项目里有没有同名技能", "只回复收到。",
                     "解释一下“看看这个项目里有没有同名技能”是什么意思",
                     "看看这个项目里有没有同名技能，然后修改它们", "Dont check for duplicate skill names",
                     "/skill-trace:skill-trace 看看这个项目里有没有同名技能", None):
            with self.subTest(prompt=text):
                self.assertIsNone(claude_project_prompt.prompt_context(dict(event, prompt=text)))
        self.assertIsNone(claude_project_prompt.prompt_context(
            dict(event, hook_event_name="SessionStart", prompt="看看这个项目里有没有同名技能")))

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

    def test_native_discovery_requires_matching_cached_payload(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.root / "profile")}):
            for host in ("codex", "claude-code"):
                target = self.root / host
                version = plugin.render(target, host)
                selector = f"{plugin.NAME}@{plugin.MARKET}"
                source = target / "plugins" / plugin.NAME
                if host == "codex":
                    cache = Path(os.environ["CODEX_HOME"]) / "plugins/cache" / plugin.MARKET / plugin.NAME / version
                    market = {"marketplaces": [{"name": plugin.MARKET, "root": str(target)}]}
                    installed = {"installed": [{"pluginId": selector, "version": version, "enabled": True}]}
                else:
                    cache = target / "test-cache"
                    market = [{"name": plugin.MARKET, "source": {"path": str(target)}}]
                    installed = [{"id": "other@elsewhere"}, {"id": selector, "version": version,
                                  "enabled": True, "scope": "user", "installPath": str(cache)}]
                shutil.copytree(source, cache)
                with patch.object(plugin, "native", side_effect=[market, installed] * 2):
                    state = plugin.host_state(host, target)
                    self.assertTrue(state["content_matches"])
                    self.assertEqual(state["loaded_path"], str(cache))
                    (cache / "skills/skill-trace/SKILL.md").write_text("stale")
                    self.assertFalse(plugin.host_state(host, target)["content_matches"])

    def test_claude_install_update_enable_and_retry(self):
        target = self.root / "claude"
        selector = f"{plugin.NAME}@{plugin.MARKET}"
        ready = {"native_registration": "installed", "enabled": True, "content_matches": True,
                 "marketplace_registered": True, "native_version": "0.5.2"}
        missing = dict(ready, native_registration="absent", enabled=None, marketplace_registered=False)
        stale = dict(ready, enabled=False, content_matches=False)
        with patch.object(plugin, "host_state", side_effect=[missing, ready, stale, ready, stale, stale]), \
                patch.object(plugin, "native") as native:
            self.assertTrue(plugin.deploy("claude-code", target)["changed"])
            native.assert_any_call("claude", "plugin", "install", selector, "--scope", "user")
            self.assertFalse(plugin.deploy("claude-code", target)["changed"])
            native.assert_any_call("claude", "plugin", "update", selector, "--scope", "user")
            native.assert_any_call("claude", "plugin", "enable", selector, "--scope", "user")
            with self.assertRaisesRegex(ValueError, "not confirmed"):
                plugin.deploy("claude-code", target)

    def test_status_and_audit_command_outputs(self):
        args = SimpleNamespace(host="cursor", plugin_action="deploy", project=self.root)
        with patch.object(Path, "home", return_value=self.root):
            for action in ("deploy", "status", "audit"):
                args.plugin_action = action
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(plugin.run(args), 0)
                data = json.loads(output.getvalue())
                if action == "status":
                    self.assertEqual(data["native_registration"], "local-directory")
                if action == "audit":
                    self.assertEqual(data["scanned_roots"], [])
            args.project = self.root / "absent"
            with redirect_stderr(io.StringIO()):
                self.assertEqual(plugin.run(args), 1)

    def test_native_failure_and_configured_data_root(self):
        self.assertEqual(plugin.native(sys.executable, "-c", "print('{}')", json_output=True), {})
        with self.assertRaisesRegex(ValueError, "failed"):
            plugin.native(sys.executable, "-c", "raise SystemExit(3)")
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root)}):
            self.assertEqual(plugin.paths("codex"), self.root / "skills-auditor/plugins/codex")
        with patch.dict(os.environ, {"XDG_DATA_HOME": "relative"}), self.assertRaises(ValueError):
            plugin.paths("codex")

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
