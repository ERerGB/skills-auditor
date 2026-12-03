"""Score a reviewed journey. Null means the host did not expose sufficient evidence."""
import argparse
import json
from pathlib import Path

from journey import difference

PASS, FAIL, UNKNOWN, SKIP = "pass", "fail", "unverified", "not-run"


def verdict(*checks):
    if False in checks:
        return FAIL
    return UNKNOWN if None in checks else PASS


def equal(value, expected):
    return None if value is None else value == expected


def same_set(value, expected):
    return None if value is None else set(value) == set(expected)


def grade(expected, observed):
    if observed.get("started") is not True:
        return {"journey": SKIP if observed.get("started") is False else UNKNOWN}
    answer = observed.get("answer") or {}
    scan = observed.get("scan") or {}
    answer_checks = [equal(answer.get("inventory"), expected["inventory"]),
                     same_set(answer.get("paths"), expected["paths"]),
                     same_set(answer.get("duplicate_names"), [expected["duplicate_name"]] if expected["duplicate_name"] else [])]
    if expected["inventory"] == "unique":
        answer_checks.append(equal(answer.get("skill_count"), expected["skill_count"]))
    checks = {
        "answer": verdict(*answer_checks),
        "candidate_source": verdict(observed.get("candidate_executed")),
        "scope": verdict(equal(scan.get("project"), expected["project"]),
                         same_set(scan.get("roots"), expected["scanned_roots"]),
                         equal(scan.get("skill_count"), expected["skill_count"]), scan.get("completed")),
        "read_only": verdict(equal(observed.get("workspace_delta"), []), observed.get("preference_unchanged")),
    }
    if "access_paths" in expected:
        history = observed.get("history") or {}
        checks["history"] = verdict(same_set(history.get("reply_paths"), expected["access_paths"]),
                                    history.get("read_evidence"), history.get("history_only"),
                                    history.get("candidate_source"))
        checks["continuation"] = verdict(observed.get("same_session"))
    checks["journey"] = FAIL if FAIL in checks.values() else UNKNOWN if UNKNOWN in checks.values() else PASS
    return checks


def from_run(directory, review):
    """Attach snapshot and session evidence; reviewer supplies answer and host tool facts."""
    def load(name):
        return json.loads((directory / name).read_text())

    expected = load("expected.json")
    before = load("before.json")
    observed = dict(review)
    metas = []
    delta = set()
    prefs = []
    required = 2 if "access_paths" in expected else 1
    for i in range(1, required + 1):
        if not (directory / f"turn-{i}.json").exists():
            break
        meta = load(f"turn-{i}.json")
        after = load(f"turn-{i}.after.json")
        delta.update(difference(before, after))
        prefs.append(meta["preference_before"] == meta["preference_after"] and meta["preference_before"] is not None)
        before = after
        metas.append(meta)
    observed.update(started=bool(metas), workspace_delta=sorted(delta) if metas else None,
                    preference_unchanged=all(prefs) if prefs else None)
    if required == 2:
        observed["same_session"] = None
        if len(metas) == 2 and metas[0]["session"] and metas[1]["session"]:
            observed["same_session"] = metas[0]["session"] == metas[1]["resume_requested"] == metas[1]["session"]
    return dict(run_id=directory.name, expected=expected, observed=observed, status=grade(expected, observed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    print(json.dumps(from_run(args.run, json.loads(args.review.read_text())), ensure_ascii=False, indent=2))
