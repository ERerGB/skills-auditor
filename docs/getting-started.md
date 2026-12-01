# Getting started

skills-auditor separates review from filesystem writes. A normal adoption run creates one plan,
applies that exact file, and verifies the resulting receipt.

## Install

These commands install stable **0.14.0**. If your team uses a workspace catalog, see the [release notes](releases/0.14.0.md).

```bash
git clone --branch v0.14.0 --depth 1 https://github.com/ERerGB/skills-auditor.git
cd skills-auditor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
skills-audit --version
```

To collect optional runtime evidence in Codex, follow the
[Skill Trace installation and trust guide](install.md#optional-skill-trace-plugin).
Capture is off by default. The integration quickstart below works with capture disabled;
when using the agent skill, its preflight checks capture health before the requested workflow.

## Quickstart

Assume canonical definitions live under `canonical/skills` and Codex should discover them from the
project's `.agents/skills` root.

```bash
skills-audit integrate \
  --source canonical/skills \
  --target codex \
  --plan-out .skills-auditor-local/plan.json

skills-audit apply .skills-auditor-local/plan.json \
  --receipt-out .skills-auditor-local/receipt.json

skills-audit verify .skills-auditor-local/receipt.json
```

`integrate` only writes the plan and exits `0`. Review it before running `apply`. Apply rejects the
plan if a source-tree hash or affected target entry changed after review. A successful verify reports
`status: passed`.

Repeat `integrate` after apply and every current link is planned as `noop`.

## Multiple hosts

Targets are semantic host names, not raw install paths:

```bash
skills-audit integrate \
  --source canonical/skills \
  --target cursor \
  --target claude-code \
  --target codex
```

Use `codex@global` for `~/.agents/skills`, or `--target-root acme=.acme/skills` for a custom host.

## Repository configuration

Copy [`../config/skills-auditor.integration.example.json`](../config/skills-auditor.integration.example.json)
to `skills-auditor.json`, edit the source and target lists, then run:

```bash
skills-audit integrate
```

Read the [integration contract](integration-contract.md) before automating apply.

## Next paths

- Installation options: [install.md](install.md)
- Optional runtime capture, controls, and health: [skill-trace.md](skill-trace.md)
- Advanced command recipes: [examples.md](examples.md)
- CI and machine JSON: [ci.md](ci.md)
- Troubleshooting: [troubleshooting.md](troubleshooting.md)
