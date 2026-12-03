import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import assess
import batch
import journey


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "batch"
        args = SimpleNamespace(output=self.root, host="codex", case=["bare"], environment="ci", sha256="a"*64)
        self.jobs = batch.plan(args, 3)
        self.plan = batch.read(self.root / "plan.json")

    def trial(self, job, delta=None):
        trial = self.root / job["id"]
        trial.mkdir()
        meta = dict(session=job["id"], cli_version="one", delta=delta or [], exit=0,
                    preference_before="a", preference_after="a")
        journey.save(trial / "setup.json", {"wheel": "a"*64})
        journey.save(trial / "expected.json", {"inventory": "unique"})
        journey.save(trial / "cloud.json", {"turns": [dict(meta=meta, raw_sha256="b"*64,
                     events=[[4, '{"type":"agent_message","text":"checked"}']])]})
        return trial

    def review(self, index):
        job = self.jobs[index]
        data = assess.packet(self.root, self.plan, job)
        review = dict(packet_sha256=assess.fingerprint(data), reviewer="example", route="bound-audit",
                      axes={k:dict(status="pass", reason="reviewed synthetic example", evidence=["T1:E4"])
                            for k in assess.AXES})
        journey.save(self.root / job["id"] / "review.json", review)
        return data, review

    def test_planned_denominator_includes_missing_trial_and_workspace_failure(self):
        self.trial(self.jobs[0])
        self.trial(self.jobs[1], ["file"])
        self.review(0)
        self.review(1)
        report = assess.process(self.root, "report")
        group = report["planned_groups"][0]
        self.assertEqual(group["counts"], {"pass": 1, "fail": 1, "unverified": 0, "not-run": 1})
        self.assertEqual(group["pass_per_scored"], 0.5)
        self.assertEqual(group["pass_per_planned"], 1/3)

    def test_reviews_bound_to_events_and_content(self):
        self.trial(self.jobs[0])
        data, review = self.review(0)
        review["axes"]["answer"]["evidence"] = ["T1:E10"]
        with self.assertRaises(ValueError):
            assess.decision(data, review)
        data["expected"]["inventory"] = "duplicate"
        with self.assertRaises(ValueError):
            assess.decision(data, review)

    def test_reused_session_rejected(self):
        for job in self.jobs[:2]:
            trial = self.trial(job)
            obj = batch.read(trial / "cloud.json")
            obj["turns"][0]["meta"]["session"] = "same"
            journey.save(trial / "cloud.json", obj)
        with self.assertRaises(ValueError):
            assess.process(self.root, "prepare")

    def test_unreviewed_and_missing_results_stay_unknown(self):
        trial = self.trial(self.jobs[0])
        group = assess.process(self.root, "report")["planned_groups"][0]
        self.assertEqual(group["counts"]["unverified"], 1)
        self.assertIsNone(group["pass_per_scored"])
        obj = batch.read(trial / "cloud.json")
        obj["turns"][0]["meta"]["preference_before"] = None
        journey.save(trial / "cloud.json", obj)
        data, review = self.review(0)
        self.assertEqual(assess.decision(data, review)[0], "unverified")

    def test_truncated_export_does_not_pass(self):
        trial = self.trial(self.jobs[0])
        obj = batch.read(trial / "cloud.json")
        obj["turns"][0]["events"].append([5, '{"result":'])
        journey.save(trial / "cloud.json", obj)
        data, review = self.review(0)
        self.assertIn("evidence_gap", data["events"]["T1:E5"])
        self.assertEqual(assess.decision(data, review)[0], "unverified")

    def test_partial_native_stream_remains_reviewable(self):
        trial = self.root / self.jobs[0]["id"]
        trial.mkdir()
        stream = trial / "turn-1.jsonl"
        stream.write_text('{"type":"item.completed","item":{"type":"agent_message","text":"started"}}\n')
        assess.process(self.root, "prepare")
        packet = batch.read(trial / "packet.json")
        self.assertEqual(packet["events"]["T1:E1"]["text"], "started")
        self.assertEqual(assess.integrity(packet), "unverified")

    def test_published_semantic_judgments_have_evidence_and_reconcile(self):
        rows = batch.read(Path(__file__).with_name("batch-reviews.json"))
        for row in rows:
            verdicts = [row["integrity"]]
            for item in row["review"]["axes"].values():
                self.assertTrue(item["reason"])
                self.assertTrue(item["evidence"])
                self.assertFalse(set(item["evidence"]) - set(row["evidence"]))
                verdicts.append(item["status"])
            self.assertEqual(row["status"], "fail" if "fail" in verdicts else "pass")
