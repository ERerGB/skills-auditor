import json
from pathlib import Path
import tempfile
import unittest

from grade import FAIL, PASS, UNKNOWN, grade
from journey import difference, fixture, snapshot, QUESTION, HISTORY, FOLLOWUP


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

    def test_cloud_matrix(self):
        bank = json.loads(Path(__file__).with_name("cloud-questions.json").read_text())
        jobs = [(row["host"], row["side"], case) for row in bank["matrix"] for case in row["cases"]]
        self.assertEqual(len(set(jobs)), 19)
        with tempfile.TemporaryDirectory() as base:
            for i, (host, side, case) in enumerate(jobs):
                run = Path(base) / str(i)
                cwd = fixture(run, host, case, distinct_child=side == "B")
                expected = json.loads((run / "expected.json").read_text())
                self.assertEqual(cwd.relative_to(run / "fixture").as_posix(), expected["project"])
                if case == "child":
                    self.assertEqual(expected["inventory"], "unique" if side == "B" else "duplicate")
                    self.assertEqual(expected["skill_count"], 2)
        self.assertEqual(bank["inventory_prompt"], QUESTION)
        self.assertEqual(bank["history_prompts"], [HISTORY, FOLLOWUP])

    def test_published_receipts(self):
        receipts = []
        for filename in ("first-run.json", "cloud-results.json"):
            receipts.extend(json.loads(Path(__file__).with_name(filename).read_text()))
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
