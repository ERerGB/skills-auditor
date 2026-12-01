import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

import jsonschema

from skills_auditor.protocol_resources import HOSTS, inspect_resources


SCHEMA = json.loads((Path(__file__).resolve().parents[1] /
                     "skills_auditor/schemas/protocol-skill-resources-v1.schema.json").read_text())


class TestResourceProtocols(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "expense-review"
        self.root.mkdir()
        self.entry = self.root / "SKILL.md"

    def entry_text(self, fields="", body=""):
        self.entry.write_text("---\nname: expense-review\ndescription: Review expenses\n" + fields + "---\n" + body)

    def report(self, host):
        result = inspect_resources(self.entry, host)
        jsonschema.validate(result, SCHEMA)
        return result

    def test_local_paths_and_provenance(self):
        assets = self.root / "assets"
        assets.mkdir()
        (assets / "report form.txt").touch()
        outside = self.root.parent / "other.txt"
        outside.touch()
        (assets / "other").symlink_to(outside)
        (assets / "loop").symlink_to("loop")
        os.mkfifo(assets / "pipe")
        self.entry_text(body=(
            "[form](assets/report%20form.txt#total) [link](https://example.invalid) [step](#total)\n\n"
            "`assets/absent` [other](assets/other) [outside](../other.txt) [dir](assets/) "
            "[pipe](assets/pipe) [loop](assets/loop)\n\nCall invoice-check.\n"))
        for host in HOSTS:
            with self.subTest(host=host):
                report = self.report(host)
                rows = report["resources"]
                self.assertEqual([r["status"] for r in rows], [
                    "file", "external", "document", "missing", "outside-entry", "outside-entry",
                    "directory", "unverified", "unverified"])
                self.assertEqual(rows[0]["location"], "lines:5-5")
                self.assertEqual(rows[3]["relation"], "mentions-path")
                self.assertTrue(all(r["source"] == self.entry.name for r in rows))
                self.assertEqual(report["source"]["sha256"], hashlib.sha256(self.entry.read_bytes()).hexdigest())

    def test_codex_metadata_is_scoped_and_optional(self):
        self.entry_text()
        self.assertNotIn("metadata_source", self.report("codex"))
        meta = self.root / "agents/openai.yaml"
        meta.parent.mkdir()
        meta.write_text("interface:\n  icon_large: ./large.png\npolicy:\n  allow_implicit_invocation: false\n"
                        "dependencies:\n  tools:\n  - type: mcp\n    value: on\n    transport: streamable_http\n"
                        "    url: https://example.invalid/mcp\n")
        report = self.report("codex")
        self.assertEqual(report["metadata_source"]["sha256"], hashlib.sha256(meta.read_bytes()).hexdigest())
        self.assertEqual(report["invocation"], {"model": False, "user": True})
        self.assertEqual(report["tools"][0]["value"], "on")
        self.assertEqual(report["tools"][0]["url"], "https://example.invalid/mcp")
        self.assertEqual(report["resources"][0]["status"], "missing")
        for invalid in ("interface: [", "interface: []", "policy: {allow_implicit_invocation: sometimes}",
                        "dependencies: {tools: abc}", "dependencies: {tools: [{}]}",
                        "interface: {icon_small: a, icon_small: b}", "a" * (1024 * 1024 + 1)):
            meta.write_text(invalid)
            with self.assertRaises(ValueError):
                inspect_resources(self.entry, "codex")
        meta.unlink()
        meta.symlink_to(self.root.parent / "external.yaml")
        with self.assertRaises(ValueError):
            inspect_resources(self.entry, "codex")
        self.assertEqual(self.report("cursor")["tools"], [])

    def test_scope_and_invocation_are_host_specific(self):
        self.entry_text("paths: 'claims/**, forms/**'\nglobs: obsolete\ndisable-model-invocation: true\n")
        self.assertEqual(self.report("cursor")["file_scope"], ["claims/**", "forms/**"])
        self.assertEqual(self.report("cursor")["invocation"], {"model": False, "user": True})
        self.entry_text("globs: ['claims/**']\nuser-invocable: no\n")
        self.assertEqual(self.report("cursor")["file_scope"], ["claims/**"])
        self.assertEqual(self.report("grok-build")["file_scope"], [])
        self.assertEqual(self.report("dsh")["invocation"], {"model": True, "user": False})
        self.entry_text("user-invocable: yes\n")
        self.assertEqual(self.report("grok-build")["invocation"], {"model": False, "user": False})
        self.assertEqual(self.report("dsh")["invocation"], {"model": True, "user": True})
        for field in ("modelInvocable: true", "user-invocable: invalid"):
            self.entry_text(field + "\n")
            with self.assertRaises(ValueError):
                inspect_resources(self.entry, "dsh")
        self.entry.write_text("---\ndescription: review\n---\n")
        self.assertEqual(self.report("grok-build")["source"]["name"], self.root.name)

    def test_dsh_resolved_definition_keeps_provider_base(self):
        doc = {"name": "expense-review", "invocation": {"modelInvocable": False, "userInvocable": True},
               "content": "[template](template.txt)"}
        (self.root / "template.txt").touch()
        for base, expected in [
            ({}, {"kind": "unspecified"}),
            ({"resourceBase": {"kind": "directory", "path": str(self.root)}}, {"kind": "directory", "value": str(self.root)}),
            ({"resourceBase": {"kind": "opaque", "description": "archive"}}, {"kind": "opaque", "value": "archive"}),
            ({"resourceBase": {"kind": "url", "url": "https://example.invalid/"}}, {"kind": "url", "value": "https://example.invalid/"})]:
            self.entry.write_text(json.dumps({**doc, **base}))
            result = self.report("dsh-definition")
            self.assertEqual(result["resource_base"], expected)
            self.assertEqual(result["resources"][0]["status"], "declared")
            self.assertEqual(result["resources"][0]["source"], "content")
        for invalid in ({"invocation": {}}, {"resourceBase": {"kind": "remote"}}, {"content": []}):
            self.entry.write_text(json.dumps({**doc, **invalid}))
            with self.assertRaises(ValueError):
                inspect_resources(self.entry, "dsh-definition")
