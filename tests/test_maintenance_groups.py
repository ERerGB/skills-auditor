"""Evidence for a tool read must come from the successful read of this template."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess

from scripts.test_groups.ai_probe import evidence, probe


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
