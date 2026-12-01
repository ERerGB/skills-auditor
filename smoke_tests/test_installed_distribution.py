"""Smoke tests for an installed skills-auditor wheel.

These tests deliberately do not import ``skills_auditor`` from the test process.
The artifact runner supplies paths to a clean virtual environment so every probe
crosses the installed distribution boundary.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


def required_path(name: str) -> Path:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} must be provided by the artifact test runner")
    return Path(value).resolve()


CLI = required_path("SKILLS_AUDITOR_CLI")
PYTHON = required_path("SKILLS_AUDITOR_PYTHON")
PROJECT_ROOT = required_path("SKILLS_AUDITOR_PROJECT_ROOT")
EXPECTED_VERSION = os.environ.get("SKILLS_AUDITOR_EXPECTED_VERSION", "")


class TestInstalledDistributionSmoke(unittest.TestCase):
    def run_process(self, *command: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as base:
            return subprocess.run(
                list(command),
                cwd=base,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

    def test_console_entry_point_reports_built_version(self) -> None:
        result = self.run_process(str(CLI), "--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout.strip(), f"skills-audit {EXPECTED_VERSION}")

    def test_module_entry_point_matches_console_entry_point(self) -> None:
        console = self.run_process(str(CLI), "--version")
        module = self.run_process(str(PYTHON), "-m", "skills_auditor", "--version")
        self.assertEqual(module.returncode, 0, module.stderr)
        self.assertEqual(module.stderr, "")
        self.assertEqual(module.stdout, console.stdout)

    def test_help_exposes_the_transactional_lifecycle(self) -> None:
        result = self.run_process(str(CLI), "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        for command in ("integrate", "apply", "verify"):
            with self.subTest(command=command):
                self.assertIn(command, result.stdout)

    def test_protocol_command_reads_links_from_installed_wheel(self) -> None:
        entry = PROJECT_ROOT / "skills" / "discover" / "SKILL.md"
        result = self.run_process(str(CLI), "protocol", str(entry))
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["source"]["name"], "skills-auditor-discover")
        self.assertIn(("references", "../../SKILL.md"),
                      [(edge["relation"], edge["target"]) for edge in report["relations"]])

    def test_resource_check_from_installed_wheel(self) -> None:
        entry = PROJECT_ROOT / "scripts/test_groups/fixture/expense-review/SKILL.md"
        result = self.run_process(str(CLI), "protocol", str(entry), "--resources", "cursor")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["host"], "cursor")
        self.assertEqual([(r["target"], r["status"]) for r in report["resources"]],
                         [("assets/expense.txt", "file")])

    def test_import_resolves_outside_the_source_checkout(self) -> None:
        probe = (
            "import json, pathlib, skills_auditor; "
            "print(json.dumps({'path': str(pathlib.Path(skills_auditor.__file__).resolve()), "
            "'version': skills_auditor.__version__}))"
        )
        result = self.run_process(str(PYTHON), "-I", "-c", probe)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        installed_path = Path(payload["path"])
        self.assertEqual(payload["version"], EXPECTED_VERSION)
        self.assertFalse(
            installed_path.is_relative_to(PROJECT_ROOT),
            f"artifact smoke imported the source checkout: {installed_path}",
        )

    def test_skill_trace_controls_work_from_installed_wheel(self) -> None:
        with tempfile.TemporaryDirectory() as base:
            settings = Path(base) / "plugin-settings.json"
            env = os.environ.copy()
            env.pop("SKILLS_AUDITOR_SKILL_TRACE", None)
            env["SKILLS_AUDITOR_SKILL_TRACE_CONFIG"] = str(settings)
            for action, enabled in (("status", False), ("enable", True), ("disable", False)):
                result = subprocess.run(
                    [str(CLI), "skill-trace", action, "--format", "json"],
                    cwd=base, env=env, capture_output=True, text=True, timeout=30, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = json.loads(result.stdout)
                self.assertEqual(payload["enabled"], enabled)
                if not enabled:
                    self.assertEqual(payload["status"], "disabled")
            self.assertEqual(sorted(path.name for path in Path(base).iterdir()), [settings.name])


if __name__ == "__main__":
    unittest.main(verbosity=2)
