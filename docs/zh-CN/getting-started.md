# 快速开始

Skills Auditor 把审核与写入文件分成两步。一次常规接入会生成一份计划，应用你审过的那一份计划，然后核验执行回执。

## 安装

以下命令安装稳定版 **0.13.0**。工作区目录用户可直接查看[本版说明](releases/0.13.0.md)。

```bash
git clone --branch v0.13.0 --depth 1 https://github.com/ERerGB/skills-auditor.git
cd skills-auditor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
skills-audit --version
```

需要在 Codex 中采集运行证据时，请按[安装与信任 Skill Trace](install.md#可选的-skill-trace-插件)操作。采集默认关闭；下面的接入流程在关闭采集时也能运行。通过对话调用这个技能时，它会先检查采集状态，再处理你的请求。

## 第一次接入

假设技能的权威源文件保存在 `canonical/skills` 中，你希望 Codex 通过项目的 `.agents/skills` 目录发现这些技能。

```bash
skills-audit integrate \
  --source canonical/skills \
  --target codex \
  --plan-out .skills-auditor-local/plan.json

skills-audit apply .skills-auditor-local/plan.json \
  --receipt-out .skills-auditor-local/receipt.json

skills-audit verify .skills-auditor-local/receipt.json
```

先运行 `integrate`。它只写入计划，成功时退出码为 `0`。查看计划，确认后再运行 `apply`。如果源目录树的哈希或受影响的目标条目在审核后发生变化，应用会被拒绝。核验成功时，`verify` 会报告 `status: passed`。

应用后再运行一次 `integrate`，已符合计划的链接会显示为 `noop`，即无需更改。

## 接入多个宿主

用宿主名称指定目标：

```bash
skills-audit integrate \
  --source canonical/skills \
  --target cursor \
  --target claude-code \
  --target codex
```

用 `codex@global` 选择 `~/.agents/skills`，或用 `--target-root acme=.acme/skills` 指定自定义宿主的根目录。

## 使用仓库配置

把[配置示例](../../config/skills-auditor.integration.example.json)复制为 `skills-auditor.json`，编辑源和目标列表，再运行：

```bash
skills-audit integrate
```

自动执行应用步骤前，请阅读[集成协议（英文）](../integration-contract.md)。

## 接下来读什么

- [安装](install.md)
- [示例](examples.md)
- [可选的运行采集、控制与健康检查（英文）](../skill-trace.md)
- [CI 与机器可读的 JSON（英文）](../ci.md)
- [故障排查（英文）](../troubleshooting.md)
