"""Prepare the isolated project and compare its full tree after the desktop audit."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

home = Path.home()
root = home / "parent"
baseline = home / "audit-before.json"


def snapshot():
    result = {}
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        value = None
        if stat.S_ISLNK(mode):
            value = os.readlink(path)
        elif stat.S_ISREG(mode):
            value = hashlib.sha256(path.read_bytes()).hexdigest()
        result[str(path.relative_to(root))] = [mode, value]
    return result


if sys.argv[1:] == ["create"]:
    root.mkdir()
    subprocess.run(["git", "init", "--quiet", str(root)], check=True)
    for project, name in [(root, "parent-only"), (root / "frontend", "child-review")]:
        for folder in ["review-one", "review-two"]:
            manual = project / ".agents" / "skills" / folder / "SKILL.md"
            manual.parent.mkdir(parents=True)
            manual.write_text(f"---\nname: {name}\ndescription: Desktop QA fixture.\n---\n\n# {folder}\n")
    baseline.write_text(json.dumps(snapshot()))
elif sys.argv[1:] == ["check"]:
    before, after = json.loads(baseline.read_text()), snapshot()
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    print(json.dumps({"project": str(root / "frontend"), "changed": changed}))
    sys.exit(bool(changed))
else:
    sys.exit("usage: fixture.py create|check")
