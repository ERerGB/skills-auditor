# skills-auditor

Manage your skills across AIs, projects and teams

## Start here

Documentation: [English](https://docs.skilltrace.workers.dev/) · [简体中文](https://docs.skilltrace.workers.dev/zh-cn/) · [中文快速开始](https://docs.skilltrace.workers.dev/zh-cn/docs/getting-started#quickstart)

- [Quickstart](https://r.skilltrace.workers.dev/r/oss/skills-auditor/readme_top/primary/quickstart/v1) — run your first audit.
- [Installation](https://r.skilltrace.workers.dev/r/oss/skills-auditor/install_block/primary/install/v1) — set up the Skill and CLI for your host.
- [Examples](https://r.skilltrace.workers.dev/r/oss/skills-auditor/readme_top/secondary/examples/v1) — find a workflow for your task.

![Three things to ask in chat: can I use this skill as is, how can I move it to my DeepSeek workspace, and how can I share skills with Tom?](docs/media/chat-starters.png)

<details>
<summary>Copy a conversation starter</summary>

```text
/skills-auditor Can I use this as is, or does it need a few changes?
```

```text
@SkillTrace, help me move my skill to @DeepSeek.
```

```text
@SkillTrace, help me share these skills with @Tom.
```

Use these as prompts in your agent's chat. Replace the example mentions with your own
workspace or recipient, then review the proposed destination before anything is shared.

</details>

## Install and start

Install the CLI from the checkout:

```bash
git clone --branch v0.14.0 --depth 1 https://github.com/ERerGB/skills-auditor.git
cd skills-auditor
pipx install .
skills-audit --version
```

Register the checkout as a skill using your host's skill directory. For global Codex, run this
from inside the checkout:

```bash
mkdir -p ~/.agents/skills
ln -s "$PWD" ~/.agents/skills/skills-auditor
```

Keep the checkout together so [SKILL.md](SKILL.md) can reach its supporting files. The
[installation guide](docs/install.md) covers other hosts and installation methods.
Then [try it in chat](#use-it-in-chat).

## Use it in chat

Start with a read-only request:

```text
/skills-auditor

Audit this workspace's skills. Show metadata issues, duplicate definitions, and integration gaps.
Plan only.
```

If your host uses natural language to select skills, ask it to run the same audit. Review the
proposed changes before you explicitly approve an apply. The agent then verifies the resulting
state and reports what changed.

## What it governs

- Find metadata issues, duplicated definitions, and host discovery gaps.
- Plan links from canonical skill definitions into local workspaces and keep differing variants visible.
- Review and verify exact changes with plans and receipts. See [managed lifecycle](docs/managed-lifecycle.md)
  for approved versions, recovery, and explicit migration from live links.

## Trust contract

Inspection is read-only. Applying a plan requires explicit approval of the reviewed source and
target state. A changed plan needs fresh approval. Deletion requires separate explicit authorization.
Verification checks the resulting files and links. Those checks cannot establish how a model will
behave when it uses a skill. See [security and dependency review](docs/security.md) and
[managed authorization and recovery](docs/managed-lifecycle.md#identity-and-authorization).

### Optional Skill Trace

Skill Trace is off by default. You can complete the first audit with capture off. For hook trust,
capture controls, and diagnostic evidence, see the [Skill Trace guide](docs/skill-trace.md).

## Documentation

Browse the [official product documentation](https://docs.skilltrace.workers.dev/), or use the
versioned guides in this repository:

- **Use:** [Troubleshooting](docs/troubleshooting.md) · [Multiple workspaces](docs/workspace-management.md) · [Alternatives](docs/alternatives.md)
- **Integrate:** [Skill contract and API](docs/skill-contract.md) · [Integration contract](docs/integration-contract.md) · [CI and automation](docs/ci.md) · [Vendir](docs/vendir-integration.md)
- **Maintain:** [Releasing](docs/releasing.md)

Requires Python 3.9 or later.

## License

The [Skills Auditor Source-Available License 1.0](LICENSE) permits personal use
and use within an organization, including commercial use. Sharing original or
modified copies outside that scope requires prior written permission from the
applicable copyright holders. Material previously released under MIT remains
available under MIT.
