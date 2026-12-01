import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import jsonschema

from skills_auditor.lifecycle import cli
from skills_auditor.lifecycle.common import LifecycleError
from skills_auditor.lifecycle.engine import Manager
from skills_auditor.protocol import inspect_document


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "skills_auditor/schemas/protocol-relations-v1.schema.json").read_text())


class TestProtocolRelations(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def report(self, kind, content):
        path = self.root / "input"
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        report = inspect_document(path, kind)
        jsonschema.validate(report, SCHEMA)
        return report["relations"]

    def test_repository_links_are_not_invocations(self):
        for path, expected in [("SKILL.md", "skills/discover/SKILL.md"),
                               ("skills/discover/SKILL.md", "../../SKILL.md")]:
            result = inspect_document(ROOT / path)
            jsonschema.validate(result, SCHEMA)
            self.assertIn(("references", expected), [(e["relation"], e["target"]) for e in result["relations"]])
            self.assertFalse(any("invocation" in e["relation"] for e in result["relations"]))
        self.assertIn("scripts/skills_audit.py", [e["target"] for e in inspect_document(ROOT / "SKILL.md")["relations"]])

    def test_markdown_and_host_fields(self):
        content = """---
name: review
description: example
allowed-tools: 'Read Bash(git diff *)'
compatibility: >-
  Requires
  Git
context: fork
agent: reviewer
---
Read [the guide][guide] or [the guide][guide].

[guide]: notes.md

`[example](untouched)`

```md
[example](hidden)
```

![sample](assets/sample.png)
"""
        edges = self.report("skill", content)
        self.assertEqual([e["target"] for e in edges],
                         ["Read Bash(git diff *)", "Requires Git", "notes.md", "notes.md", "assets/sample.png"])
        claude = self.report("claude-skill", content)
        self.assertIn({"relation": "delegates-to", "location": "frontmatter.context", "target": "reviewer"}, claude)
        self.assertEqual(self.report("claude-skill", content.replace("agent: reviewer\n", ""))[2]["target"], "general-purpose")
        self.assertEqual(self.report("claude-skill", content.replace("context: fork", "context: normal")), edges)
        self.assertEqual([e["target"] for e in self.report("claude-agent",
                         "---\nname: robot\nskills:\n  - on\n  - review\n---\n")], ["on", "review"])

    def test_configuration_and_attempts_remain_distinct(self):
        roots = self.report("claude-plugin", {"name": "office", "skills": "./extra/"})
        self.assertEqual([e["target"] for e in roots], ["skills/", "./extra/"])
        request = {"container": {"skills": [{"skill_id": "review", "type": "custom", "version": "latest"}]}}
        edge, = self.report("claude-request", request)
        self.assertEqual((edge["relation"], edge["requested_version"]), ("offers-skill", "latest"))
        self.assertEqual(self.report("claude-request", {"container": "old-container"}), [])
        event = {"hook_event_name": "PreToolUse", "session_id": "session-A", "tool_name": "Skill",
                 "tool_input": {"skill": "team:review", "args": "private text"}}
        attempt, = self.report("claude-hook", event)
        self.assertEqual(attempt, {"relation": "attempts-invocation", "location": "/tool_input/skill",
                                   "target": "team:review", "session": "session-A"})
        self.assertEqual(self.report("claude-hook", dict(event, tool_name="Read")), [])
        self.assertEqual(self.report("claude-hook", dict(event, hook_event_name="PostToolUse")), [])

    def test_bad_inputs(self):
        for text in ("no header", "---\nname: x", "---\nname: a\nname: b\n---",
                     "---\nname: []\n---", "---\n[unclosed\n---", "---\nplain\n---",
                     "---\nname: a\nallowed-tools: {x: y}\n---"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.report("skill", text)
        for kind, payload in [("bad", {}), ("claude-agent", "---\nskills: [x]\n---"),
                              ("claude-request", []), ("claude-request", {"container": {"skills": {}}}),
                              ("claude-plugin", {"name": "x", "skills": [3]}), ("skill", "x" * (1024 * 1024 + 1))]:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.report(kind, payload)
        with self.assertRaises(LifecycleError):
            self.report("claude-plugin", '{"name":"a","name":"b"}')

    def test_inspect_installed_updated_and_rolled_back_version(self):
        source = self.root / "src"
        entry = source / "nested" / "SKILL.md"
        entry.parent.mkdir(parents=True)
        head = "---\nname: example\ndescription: example\n---\n"
        entry.write_text(head + "[guide](first.md)\n")
        (entry.parent / "first.md").write_text("Old template")
        manager = Manager(self.root / "project")
        self.addCleanup(manager.repository.close)

        def apply(operation, **args):
            plan = manager.plan(operation, **args)
            return manager.apply(plan, approve_plan_id=plan["plan_id"])

        receipt = apply("install", source=source, target=self.root / "installed", entrypoint="nested")
        first, installation = receipt["version_id"], receipt["installation_id"]
        entry.write_text(head + "[guide](second.md)\n")
        update = apply("update", source=source, installation_id=installation)
        second = manager.protocol_relations(update["version_id"])
        self.assertEqual([e["target"] for e in second["relations"]], ["second.md"])
        apply("rollback", installation_id=installation, version_id=first)
        current = manager.get_installation(installation)["version_id"]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(["--project-root", str(manager.project_root), "protocol", current, "--format", "json"]), 0)
        report = json.loads(output.getvalue())
        jsonschema.validate(report, SCHEMA)
        self.assertEqual(report["source"]["version_id"], first)
        self.assertEqual(report["source"]["file"], "nested/SKILL.md")
        self.assertEqual([e["target"] for e in report["relations"]], ["first.md"])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(["--project-root", str(manager.project_root), "protocol", current,
                                       "--resources", "codex", "--format", "json"]), 0)
        resources = json.loads(output.getvalue())
        self.assertEqual(resources["source"]["version_id"], first)
        self.assertEqual(resources["resources"][0]["status"], "file")
        newer = manager.protocol_relations(update["version_id"], resources="codex")
        self.assertEqual(newer["resources"][0]["status"], "missing")
        installed_entry = (self.root / "installed" / "SKILL.md").resolve()
        installed_entry.chmod(0o644)
        installed_entry.write_text(head)
        with self.assertRaises(LifecycleError) as err:
            manager.protocol_relations(first)
        self.assertEqual(err.exception.code, "snapshot_corrupt")
