#!/usr/bin/env python3
"""Fail when built distributions omit the public integration contract."""

from __future__ import annotations

import argparse
import runpy
import tarfile
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERSION = runpy.run_path(str(PROJECT_ROOT / "skills_auditor" / "_version.py"))["__version__"]


PACKAGE_FILES = {
    "skills_auditor/__init__.py",
    "skills_auditor/__main__.py",
    "skills_auditor/_version.py",
    "skills_auditor/cli.py",
    "skills_auditor/plugin.py",
    "skills_auditor/project_audit.py",
    "skills_auditor/claude_project_prompt.py",
    "skills_auditor/protocol.py",
    "skills_auditor/protocol_resources.py",
    "skills_auditor/schemas/protocol-skill-resources-v1.schema.json",
    "skills_auditor/schemas/protocol-relations-v1.schema.json",
    "skills_auditor/environments.py",
    "skills_auditor/integration.py",
    "skills_auditor/ledger.py",
    "skills_auditor/observability.py",
    "skills_auditor/skill_trace.py",
    "skills_auditor/resource_scope.py",
    "skills_auditor/handbook_pilot.py",
    "skills_auditor/state_machine.py",
    "skills_auditor/workspace/__init__.py",
    "skills_auditor/workspace/common.py",
    "skills_auditor/workspace/catalog.py",
    "skills_auditor/workspace/directory.py",
    "skills_auditor/workspace/dependencies.py",
    "skills_auditor/schemas/workspace-skill-dependencies-v1.schema.json",
    "skills_auditor/workspace/registry.py",
    "skills_auditor/workspace/sources.py",
    "skills_auditor/workspace/providers.py",
    "skills_auditor/workspace/node.py",
    "skills_auditor/workspace/service.py",
    "skills_auditor/workspace/worker.py",
    "skills_auditor/workspace/cli.py",
    "skills_auditor/workspace/grok.py",
    "skills_auditor/schemas/workspace-declaration-v1.schema.json",
    "skills_auditor/lifecycle/__init__.py",
    "skills_auditor/lifecycle/batch.py",
    "skills_auditor/lifecycle/capture.py",
    "skills_auditor/lifecycle/common.py",
    "skills_auditor/lifecycle/context.py",
    "skills_auditor/lifecycle/cli.py",
    "skills_auditor/lifecycle/engine.py",
    "skills_auditor/lifecycle/guards.py",
    "skills_auditor/lifecycle/locking.py",
    "skills_auditor/lifecycle/incidents.py",
    "skills_auditor/lifecycle/invocation.py",
    "skills_auditor/lifecycle/pending.py",
    "skills_auditor/lifecycle/repository.py",
    "skills_auditor/lifecycle/retention.py",
    "skills_auditor/lifecycle/snapshots.py",
    "skills_auditor/lifecycle/status.py",
    "skills_auditor/schemas/error-v1.schema.json",
    "skills_auditor/schemas/integration-plan-v1.schema.json",
    "skills_auditor/schemas/integration-receipt-v1.schema.json",
    "skills_auditor/schemas/integration-spec-v1.schema.json",
    "skills_auditor/schemas/integration-verification-v1.schema.json",
    "skills_auditor/schemas/lifecycle-status-v1.schema.json",
    "skills_auditor/schemas/lifecycle-core-v1.schema.json",
    "skills_auditor/schemas/lifecycle-batch-v1.schema.json",
    "skills_auditor/schemas/lifecycle-capture-evidence-v1.schema.json",
    "skills_auditor/schemas/lifecycle-incident-v1.schema.json",
    "skills_auditor/schemas/lifecycle-incident-list-v1.schema.json",
    "skills_auditor/schemas/lifecycle-investigation-v1.schema.json",
    "skills_auditor/schemas/lifecycle-invocation-v1.schema.json",
    "skills_auditor/schemas/lifecycle-retention-plan-v1.schema.json",
    "skills_auditor/schemas/lifecycle-retention-receipt-v1.schema.json",
}


def only_match(root: Path, pattern: str) -> Path:
    matches = sorted(root.glob(pattern))
    if len(matches) != 1:
        raise SystemExit(f"expected one {pattern!r} in {root}, found {len(matches)}")
    return matches[0]


def check_wheel(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        plugin_data = "skills_auditor/plugin_data/"
        plugin_files = {"SKILL.md", ".agents/plugins/marketplace.json",
                        "plugins/skill-trace/.codex-plugin/plugin.json",
                        "plugins/skill-trace/skills/skill-trace/SKILL.md",
                        "plugins/skill-trace/hooks/hooks.json", "plugins/skill-trace/scripts/sensor_hook.py"}
        plugin_files.update(f"skills/{cycle}/SKILL.md" for cycle in
                            ("discover", "dedup", "route", "traces", "sync", "close"))
        missing = (PACKAGE_FILES | {plugin_data + f for f in plugin_files}) - names
        if missing:
            raise SystemExit(f"wheel is missing: {sorted(missing)}")
        metadata_name = only_name(names, ".dist-info/METADATA")
        entry_points_name = only_name(names, ".dist-info/entry_points.txt")
        license_name = only_name(names, ".dist-info/licenses/LICENSE")
        metadata = archive.read(metadata_name).decode("utf-8")
        entry_points = archive.read(entry_points_name).decode("utf-8")
        archive.read(license_name)

    required_metadata = {
        f"Version: {VERSION}",
        "License-Expression: LicenseRef-Skills-Auditor-1.0",
        "License-File: LICENSE",
    }
    for line in required_metadata:
        if line not in metadata:
            raise SystemExit(f"wheel metadata is missing {line!r}")
    if "skills-audit = skills_auditor.cli:main" not in entry_points:
        raise SystemExit("wheel entry points do not expose skills-audit")


def only_name(names: set[str], suffix: str) -> str:
    matches = sorted(name for name in names if name.endswith(suffix))
    if len(matches) != 1:
        raise SystemExit(f"expected one archive member ending in {suffix!r}")
    return matches[0]


def check_sdist(path: Path) -> None:
    prefix = f"skills_auditor-{VERSION}/"
    required = {prefix + name for name in PACKAGE_FILES}
    required.update(
        {
            prefix + "LICENSE",
            prefix + "README.md",
            prefix + "SKILL.md",
            prefix + "docs/resource-scopes.md",
            prefix + "e2e_tests/test_installed_resource_scope.py",
            prefix + "plugins/skill-trace/.codex-plugin/plugin.json",
            prefix + "plugins/skill-trace/hooks/hooks.json",
            prefix + "plugins/skill-trace/scripts/sensor_hook.py",
            prefix + "plugins/skill-trace/skills/skill-trace/SKILL.md",
            prefix + ".agents/plugins/marketplace.json",
            prefix + "docs/skill-trace.md",
            prefix + "docs/handbook-pilot.md",
            prefix + "docs/handbook-calibration.md",
            prefix + "config/skills-auditor.integration.example.json",
            prefix + "docs/integration-contract.md",
            prefix + "docs/managed-lifecycle.md",
            prefix + "docs/workspace-management.md",
            prefix + "docs/grok-environments.md",
            prefix + "config/skills-auditor.workspace.example.json",
            prefix + "e2e_tests/test_installed_workspace.py",
            prefix + "docs/lifecycle-goal.md",
            prefix + "docs/lifecycle-state-model.md",
            prefix + "docs/lifecycle-model-verification.md",
            prefix + "docs/lifecycle-trace-alignment.md",
            prefix + "docs/releasing.md",
            prefix + "docs/vendir-integration.md",
            prefix + "docs/releases/0.9.0.md",
            prefix + "docs/releases/0.10.0.md",
            prefix + "config/potology-vendir/vendir.yml",
            prefix + "config/potology-vendir/vendir.lock.yml",
            prefix + "config/potology-vendir/skills-auditor.json",
            prefix + "experiments/vendir-potology/CLOUD.md",
            prefix + "tests/test_integration_dependencies.py",
            prefix + "scripts/check_distribution.py",
            prefix + "scripts/check_markdown.py",
            prefix + "scripts/run_artifact_tests.py",
            prefix + "smoke_tests/test_installed_distribution.py",
            prefix + "e2e_tests/test_installed_cli_lifecycle.py",
            prefix + "e2e_tests/test_installed_managed_lifecycle.py",
            prefix + "e2e_tests/test_installed_lifecycle_trace.py",
            prefix + "tests/test_integration.py",
            prefix + "tests/test_lifecycle_schemas.py",
            prefix + "tests/test_lifecycle_batch_schemas.py",
            prefix + "tests/test_lifecycle_docs.py",
            prefix + "tests/lifecycle_model.py",
            prefix + "tests/test_lifecycle_model_context.py",
            prefix + "tests/test_lifecycle_model_sequences.py",
            prefix + "tests/test_lifecycle_model_retention.py",
            prefix + "tests/test_lifecycle_capture.py",
            prefix + "tests/test_lifecycle_capture_consumers.py",
            prefix + "tests/test_lifecycle_trace_cli.py",
        }
    )
    with tarfile.open(path, "r:gz") as archive:
        names = set(archive.getnames())
    missing = required - names
    if missing:
        raise SystemExit(f"source distribution is missing: {sorted(missing)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dist", type=Path)
    args = parser.parse_args()
    wheel = only_match(args.dist, "skills_auditor-*.whl")
    sdist = only_match(args.dist, "skills_auditor-*.tar.gz")
    check_wheel(wheel)
    check_sdist(sdist)
    print(f"checked {wheel.name} and {sdist.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
