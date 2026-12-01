"""Evidence for a tool read must come from the successful read of this template."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch
from subprocess import CompletedProcess

from scripts.test_groups.ai_probe import evidence, probe
from scripts.test_groups.runtime_probes import cursor_cli_models, cursor_read, dsh_evidence, probe_runtime


class ExpenseReadEvidence(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.template = self.project/"assets/expense.txt"
        self.field = "review_field=synthetic"

    def parse(self, client, events):
        return evidence(client, events, self.project, self.template, self.field)

    def test_codex_requires_direct_successful_cat(self):
        def command(cmd, code=0):
            return dict(type="item.completed", item=dict(type="command_execution", command=cmd,
                                                         aggregated_output=self.field, exit_code=code))
        self.assertEqual(self.parse("codex", [command("/bin/bash -lc 'cat assets/expense.txt'")]), (None, self.field))
        for event in [command("cat assets/expense.txt", 1), command("cat other/expense.txt"),
                      command("echo review_field=synthetic # cat assets/expense.txt"),
                      dict(type="item.completed", item=dict(type="agent_message", text=self.field))]:
            with self.subTest(event=event):
                self.assertEqual(self.parse("codex", [event]), (None, None))

    def test_claude_catalog_and_correlated_read_are_independent(self):
        listing = dict(type="system", subtype="init", skills=["expense-review"])
        only_command = dict(type="system", subtype="init", slash_commands=["expense-review"])
        self.assertEqual(self.parse("claude-code", [only_command]), (False, None))
        calls = dict(type="assistant", message={"content":[dict(type="tool_use", id="read-1", name="Read",
                                                                input={"file_path":str(self.template)})]})
        def reply(ref, error=False):
            return dict(type="user", message={"content":[dict(type="tool_result", tool_use_id=ref,
                                                             is_error=error, content="1\t"+self.field)]})
        self.assertEqual(self.parse("claude-code", [calls, reply("read-1")]), (None, self.field))
        self.assertEqual(self.parse("claude-code", [listing,calls,reply("read-1")]), (True, self.field))
        for events in ([reply("read-1")], [calls,reply("different")], [calls,reply("read-1",True)]):
            self.assertEqual(self.parse("claude-code", [listing,*events]), (True, None))

    def test_cli_provider_failure_is_unverified_even_without_json_events(self):
        template = self.project/".claude/skills/expense-review/assets/expense.txt"
        template.parent.mkdir(parents=True)
        template.write_text(self.field)

        for message, reason in (("Not logged in", "credential"),
                                ("API key is not scoped to a workspace; send anthropic-workspace-id", "workspace-scope")):
            with self.subTest(reason=reason):
                def denied(command, **kwargs):
                    kwargs["stderr"].write(message)
                    return CompletedProcess(command, 1)

                with patch("shutil.which", return_value="claude"), \
                        patch.dict("os.environ", ANTHROPIC_API_KEY="fixture"), \
                        patch("subprocess.check_output", return_value="1.2.3"), \
                        patch("subprocess.run", side_effect=denied):
                    result = probe("claude-code", self.project, self.project/reason)
                self.assertEqual(result["unavailable"], reason)
                self.assertFalse(result["completed"])
                self.assertIsNone(result["tool_value"])

    def test_cursor_requires_completed_read_of_installed_template(self):
        def read(path, value):
            return dict(type="tool_call", subtype="completed", tool_call={
                "readToolCall": dict(args={"path": str(path)}, result={"success": {"content": value}})})
        valid = read(self.template, self.field)
        self.assertEqual(cursor_read([valid], self.project, self.template, self.field), self.field)
        for event in (dict(valid, subtype="started"), read(self.project / "other", self.field),
                      read(self.template, "wrong"), dict(type="result", result=self.field)):
            self.assertIsNone(cursor_read([event], self.project, self.template, self.field))

    def test_dsh_requires_native_skill_and_correlated_read(self):
        entry = self.project / "SKILL.md"
        entry.write_text("---\nname: expense-review\n---\nUse the template.")
        load = dict(type="tool_call", callId="s", tool="skill", input={"name": "expense-review"})
        read = dict(type="tool_call", callId="r", tool="read", input={"file_path": str(self.template)})
        loaded = dict(type="tool_result", callId="s", status="completed",
                      result='<skill_content name="expense-review">Use the template.</skill_content>')
        value = dict(type="tool_result", callId="r", status="completed", result="1: " + self.field)
        def check(events):
            return dsh_evidence(events, self.project, entry, self.template, self.field)
        self.assertEqual(check([load, loaded, read, value]), (True, self.field))
        self.assertEqual(check([load, value, read, loaded]), (True, None))
        self.assertEqual(check([read, dict(value, status="error")]), (False, None))
        self.assertEqual(check([load, dict(loaded, result="expense-review"), value]), (False, None))

    def test_cursor_checks_actual_model_and_never_falls_back(self):
        entry = self.project / ".agents/skills/expense-review/assets/expense.txt"
        entry.parent.mkdir(parents=True)
        entry.write_text(self.field)
        available = [{"modelId": "grok-test", "name": "Grok Test"}]
        cases = [(available, "Grok Test", "Grok Test"), (available, "Grok 4.7 High", "Grok 4.7 High"), (available, "Auto", None), ([], None, None)]
        for catalog, observed, expected in cases:
            events = [dict(type="system", subtype="init", model=observed),
                      dict(type="result", subtype="success", is_error=False)]
            with patch("scripts.test_groups.runtime_probes.cursor_cli_models", return_value=[{"modelId": "other"}]), \
                    self.subTest(observed=observed), patch("shutil.which", return_value="cursor-agent"), \
                    patch.dict("os.environ", CURSOR_API_KEY="test"), \
                    patch("subprocess.check_output", return_value="2026.11.22-test"), \
                    patch("scripts.test_groups.runtime_probes.cursor_catalog", new_callable=AsyncMock,
                          return_value=(True, catalog)), \
                    patch("subprocess.run", return_value=CompletedProcess([], 0, "\n".join(map(json.dumps, events)), "")) as run:
                result = probe_runtime("cursor-grok", self.project)
                self.assertEqual(result.get("model"), expected)
                if catalog:
                    command = run.call_args.args[0]
                    self.assertEqual(command[command.index("--model") + 1], "grok-test")
                else:
                    run.assert_not_called()
                    self.assertEqual(result["unavailable"], "grok-unavailable")

    def test_cli_catalog_handles_display_names_and_current_default_markers(self):
        output = "Available models\n\n\x1b[32mgrok-4.7\x1b[0m - Grok 4.7 (current, default)\nauto - Auto\n"
        with patch("subprocess.run", return_value=CompletedProcess([], 0, output, "")):
            self.assertEqual(cursor_cli_models("cursor-agent", self.project, {}),
                             [{"modelId": "grok-4.7", "name": "Grok 4.7"}, {"modelId": "auto", "name": "Auto"}])
