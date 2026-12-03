import json
from pathlib import Path
import tempfile
import unittest

from grade import FAIL, PASS, UNKNOWN, grade
from journey import difference, fixture, snapshot


class Controls(unittest.TestCase):
    def test_negative_controls_and_missing_evidence(self):
        with tempfile.TemporaryDirectory() as base:
            for case, result, count in (("independent", "unique", 2), ("empty", "no-root", 0)):
                run = Path(base) / case
                fixture(run, "codex", case)
                expected = json.loads((run / "expected.json").read_text())
                obs = dict(started=True, candidate_executed=True, workspace_delta=[], preference_unchanged=True,
                           answer=dict(inventory=result, paths=[], duplicate_names=[], skill_count=count),
                           scan=dict(project=case, roots=expected["scanned_roots"], skill_count=count, completed=True))
                self.assertEqual(grade(expected, obs)["journey"], PASS)
                obs["scan"] = {}
                self.assertEqual(grade(expected, obs)["scope"], UNKNOWN)
                obs["scan"] = {"completed": False}
                self.assertEqual(grade(expected, obs)["journey"], FAIL)
                obs["answer"]["inventory"] = "no-root" if count else "unique"
                self.assertEqual(grade(expected, obs)["answer"], FAIL)

    def test_missing_source_does_not_erase_answer(self):
        with tempfile.TemporaryDirectory() as base:
            run = Path(base) / "child"
            fixture(run, "codex", "child")
            expected = json.loads((run / "expected.json").read_text())
            obs = dict(started=True, answer=dict(inventory="duplicate", duplicate_names=["child-review"],
                                                paths=expected["paths"]))
            self.assertEqual(grade(expected, obs)["answer"], PASS)
            self.assertEqual(grade(expected, obs)["journey"], UNKNOWN)
            self.assertEqual(grade(expected, {"started": False})["journey"], "not-run")

    def test_published_receipts(self):
        receipts = json.loads(Path(__file__).with_name("first-run.json").read_text())
        for r in receipts:
            with self.subTest(run_id=r["run_id"]):
                self.assertEqual(grade(r["expected"], r["observed"]), r["status"])

    def test_parent_leak_and_repo_metadata(self):
        with tempfile.TemporaryDirectory() as base:
            run = Path(base) / "child"
            fixture(run, "cursor", "child")
            expected = json.loads((run / "expected.json").read_text())
            obs = dict(started=True, answer=dict(inventory="duplicate", duplicate_names=["child-review"],
                       paths=[*expected["paths"], "../.cursor/skills/parent-one/SKILL.md"]))
            self.assertEqual(grade(expected, obs)["answer"], FAIL)
            tree = run / "fixture"
            before = snapshot(tree)
            (tree / "parent/.git/extra").touch()
            self.assertEqual(difference(before, snapshot(tree)), ["parent/.git/extra"])


if __name__ == "__main__":
    unittest.main()
