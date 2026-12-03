# 安装 Skills Auditor

本指南使用稳定版 **0.14.0**。安装后运行 `skills-audit --version` 核对版本。参阅[本版变更](releases/0.14.0.md)。

需要 Python 3.9 或更高版本。在 Python 3.9 和 3.10 上，安装程序会安装已声明的 `tomli` 依赖来解析 TOML；Python 3.11 及以上使用标准库。

## 用 pipx 安装 GitHub 发布的 wheel

要在全局使用 CLI，同时让它独立于项目环境，请运行：

```bash
pipx install https://github.com/ERerGB/skills-auditor/releases/download/v0.14.0/skills_auditor-0.14.0-py3-none-any.whl
skills-audit --version
```

## 部署到聊天宿主

先安装本版 CLI，再运行 `skills-audit plugin deploy --host codex`。Claude Code 使用
`--host claude-code`，Cursor 使用 `--host cursor`。在新项目会话中选择 Skill Trace，
直接问「看看这个项目里有没有同名技能」。插件提供八个技能入口，调用部署时绑定的 Python。

`skills-audit plugin status --host codex` 可查看来源、版本和宿主注册状态。部署范围为当前用户。
Cursor 需要客户端允许本地插件导入，启用状态在实际界面核实。升级 CLI 后重新部署；
已有同名不同源插件时请使用独立测试配置或核对其所有者。Codex 包保留可选的采集 hooks。

启用插件 hooks 时，Claude Code 每次提交提示都会运行插件自带的小型本地命令。
它识别「看看这个项目里有没有同名技能」等独立提问，引导 Claude 在当前会话目录
执行只读盘点。其他提示不会收到这条指令。该命令不保存提示，也不改变技能访问记录
的采集开关。宿主禁用插件 hooks 时，这项路由也会停用。

只读命令 `skills-audit plugin audit --host codex --project .` 返回实际扫描目录、同名路径和读取错误。
同一份手册的多个别名按一份计算。扫描目录为空表示当前项目没有技能目录，出现读取错误时结果为不完整。

## 使用虚拟环境

```bash
git clone --branch v0.14.0 --depth 1 https://github.com/ERerGB/skills-auditor.git
cd skills-auditor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
skills-audit --version
```

仅在开发 Skills Auditor 本身时使用 `python -m pip install -e .`。

## 注册为对话技能

在终端中使用只需安装 CLI。要从对话发起任务，还要让宿主能在技能目录中找到仓库根目录的 [SKILL.md](../../SKILL.md)。

保留完整的仓库检出目录，把整个目录链接为一个技能。例如，在 Codex 中全局注册：

```bash
mkdir -p ~/.agents/skills
ln -s /absolute/path/to/skills-auditor ~/.agents/skills/skills-auditor
```

根据宿主和使用范围选择目录：

| 宿主 | 当前项目 | 全局 |
| --- | --- | --- |
| Cursor | `.cursor/skills` | `~/.cursor/skills` |
| Claude Code | `.claude/skills` | `~/.claude/skills` |
| Codex | `.agents/skills` | `~/.agents/skills` |

目标位置应当还没有名为 `skills-auditor` 的条目。如果已有条目，先检查，再决定是否替换或重建链接。对于仅在会话启动时发现技能的宿主，注册后新开一次对话，输入 `/skills-auditor`，或用自然语言说明要做的事。

## 无需安装的入口

在仓库检出目录中直接运行：

```bash
python3 scripts/skills_audit.py --help
```

也可以用等效的模块入口：

```bash
python3 -m skills_auditor --help
```

## 可选的 Skill Trace 插件

以下控制项需要 Skills Auditor CLI 0.8.0 或更高版本，以及 Skill Trace 0.2.0 或更高版本。审计功能可以独立于运行采集使用。单独安装的 `skill-trace` 插件可把钩子事件写到本机供以后检查。采集默认关闭，从 0.1.x 升级后也是如此。下列设置仅适用于此插件的钩子。

### 安装插件及其 Python 核心

保留前面使用的仓库目录，注册本地插件市场并安装插件：

```bash
codex plugin marketplace add /absolute/path/to/skills-auditor
codex plugin add skill-trace@skills-auditor-local
```

钩子调用 Codex 宿主环境里的 `python3`。使用本地市场时，包装脚本会在注册的仓库目录中查找 `skills_auditor`，因此请保留该目录。也可以在用于启动 Codex 的虚拟环境中运行 `python3 -m pip install /absolute/path/to/skills-auditor`，把包安装到该解释器。只安装 pipx CLI 无法让其他 Python 解释器导入这个包。需要时可用 `SKILLS_AUDITOR_REPO` 显式指定仓库路径，并确保 Codex 继承这个变量。钩子通过 `PLUGIN_ROOT` 定位脚本，支持从其他项目调用，也支持含空格的路径。

### 审核并信任插件钩子

以与桌面应用相同的操作系统用户和 `CODEX_HOME` 打开交互式 Codex CLI：

```bash
codex
```

在 CLI 内输入交互命令 `/hooks`。选择 `skill-trace@skills-auditor-local`，检查已安装的 `hooks/hooks.json` 及脚本，然后审核并信任 `SessionStart`、`PreToolUse`、`PostToolUse` 和 `Stop` 处理程序。重新启用其中曾手动关闭、且这次需要使用的处理程序。

安装或启用插件之后，仍需单独信任其钩子。Codex 的用户配置记录与当前钩子定义哈希对应的信任；新增或变更的定义在重新审核前会被跳过。仅信任项目无法授予插件钩子信任。不要跨机器复制受信任的哈希，也不要在安装本插件时修改宿主全局钩子开关。参阅[官方钩子信任说明（英文）](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)和[插件钩子的行为（英文）](https://learn.chatgpt.com/docs/hooks#plugin-bundled-hooks)。

### 选择开启采集并在任务内验证

```bash
skills-audit skill-trace enable
```

这只会把插件偏好保存到 `$CODEX_HOME/skill-trace.json`（通常为 `~/.codex/skill-trace.json`）。Codex 的钩子信任仍需单独设置。安装或更新钩子后新开桌面任务，让 Agent 在一次单独的工具调用中读取本地 `SKILL.md`，然后在同一任务内运行：

```bash
skills-audit skill-trace check
skills-audit audit-sensor-logs
```

`healthy` 要求最近的 `PreToolUse` 和 `PostToolUse` 写入来自相同任务和工作目录。第一次调用有时会在它自身的后置钩子完成前显示 `unverified`，此时请在下一次工具调用中复查。手工调用成功只能作为冒烟测试，无法证明 Codex 派发了钩子，也无法验证与任务关联的使用情况。在任务外的终端检查时，请切换到任务工作目录，并传入 `--session-id <task-id>`。

### 关闭或重新开启 Skill Trace 采集

```bash
skills-audit skill-trace disable
skills-audit skill-trace status
skills-audit skill-trace enable
```

关闭采集后，后续钩子调用会跳过载荷读取和传感器写入。小型钩子进程仍可能启动；若连进程也要停止，请在 CLI 的 `/hooks` 中仅关闭本插件的处理程序，或只禁用 Skill Trace 插件。

临时覆盖偏好时，在启动 Codex **之前**设置 `SKILLS_AUDITOR_SKILL_TRACE=0` 或 `1`。Agent 在工具 shell 中修改环境变量不会改变桌面钩子运行器的环境。该变量优先于已保存的偏好，`status` 会显示其来源。`SKILLS_AUDITOR_SKILL_TRACE_CONFIG` 可覆盖插件设置文件的位置，前提是 Codex 与钩子运行器都继承它。

如需更改日志根目录，请在宿主环境设置 `SKILLS_AUDITOR_LOG_DIR`，保证写入器和检查器使用相同目录。相对路径以任务工作目录为基准解析。

### 升级已有安装

更新仓库，并重新安装或升级 Python CLI，直到其版本支持这些控制项。更新本地市场并重新安装或升级 Skill Trace 插件，确认版本至少为 0.2.0。修改源码仓库本身不会替换缓存中的插件。检查变化的 `/hooks` 处理程序，启动新任务，然后按上面的方法核验。升级会保留既有的关闭采集偏好；如需开启，再显式启用即可。

诊断时可参阅[设计、证据边界与健康状态](skill-trace.md)。

## 升级 CLI

```bash
pipx install --force https://github.com/ERerGB/skills-auditor/releases/download/v0.14.0/skills_auditor-0.14.0-py3-none-any.whl
```

从 Git URL 安装时，若环境无法自动解析升级版本，请指定所需的标签或提交重新安装。

## 核验包内容

发布版本以 `skills_auditor/_version.py` 为准。构建产物包含[项目许可证](../../LICENSE)、文档、配置示例和带版本的 JSON Schema。维护者可运行[完整的发布检查（英文）](../releasing.md)。
