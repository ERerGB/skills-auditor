# 配置 Grok Build 宿主

研究已于 2026-11-04 对照官方文档进行核实。本文档记录了已实现的 Grok Build CLI 集成。Grok Bot 云端注册、插件分发及原生登录/信任不在本次迭代范围内。

## 产品身份与执行环境是分离的

| 界面 | 审计器分类 | 相关边界 |
| --- | --- | --- |
| 在 Cursor CLI 中选择的 Grok 模型 | 现有 `cursor` 技能主机，带模型选择 | 模型更改不会创建新的机器、工作区或安装 |
| Grok Build CLI | 独立 `grok` 技能主机 | 原生 `.grok/skills`, 拥有自己的配置和原生发现 |
| Grok Bot | 远程执行环境及 Bot 身份 | 账户的云计算机拥有文件系统状态；多个 Bot 共享该状态 |

[Cursor Grok 页面](https://cursor.com/grok) 确认 Grok 模型可通过 Cursor 的 CLI 及其他界面使用。但这并不意味着所有 Grok 产品都使用 Cursor 的原生技能目录。

[Grok Build](https://docs.x.ai/build/overview) 提供了自己的 TUI、无头 CLI 和 ACP 接口。其 [技能契约](https://docs.x.ai/build/features/skills-plugins-marketplaces) 使用项目 `.grok/skills` 直到仓库根目录，用户 `.grok/skills` 及配置的额外路径。它还兼容 Claude Code 内容和用户 `.agents/skills`. `GROK_HOME` 可以更改其用户配置位置。实现必须检查这些加载界面及同名冲突；
直接将 `grok` 别名指向 Auditor 的 `cursor` 描述符会遗漏这些情况。

## Grok Bot 的云计算机

[官方计算机模型](https://docs.x.ai/grok-bot/computer-and-apps) 表示持久计算机属于用户账户。Bot 共享文件、浏览器会话和命令行凭据；不同屏幕不隔离存储。
[Bot 概览](https://docs.x.ai/grok-bot/overview) 指出 Cursor 云是执行基础设施。

因此，将一个已验证的计算机/实例生成视为一个环境。将每个实际项目目录注册为工作区。保持 Bot 身份独立；不要为每个 Bot 创造独立机器或安全边界。新计算机代需要重新注册和本地批准，类似其他提供商。

私有 Bot 技能是共享库，在 Connect 应用下有每个 Bot 的可用性控制。[技能和例程](https://docs.x.ai/grok-bot/skills-routines-and-automations) 描述了此应用级工作流。它未建立可写的
`SKILL.md` 目录契约或控制器可访问的 SSH/API 传输通道。云文件系统、私有技能库和启用的应用是不同的注册界面。符号链接检查无法证明 Bot 可见性。

在实现 Bot 适配器前，需验证具体账户/计算机、其实例代、批准的执行/访问路径及原生技能库契约。现有目标本地工作流可在已验证的云终端内运行；控制器驱动的交付需要实际支持的路径。不要添加无法执行或验证操作的名义 `grok-bot` 提供商。

## 显式启用 Grok Build

`grok` 是一个附加的主机选择。现有工作区和源默认仍为
`codex`, `cursor`, `claude-code`；它们不会自动选择 Grok。所选源的 `platforms` 和工作区的 `platforms` 必须包含
`grok`。对于仅 Grok 工作区声明：

```json
{
  "schema_version": "skills-auditor-workspace-declaration/v1",
  "baseline": ["grok-baseline"],
  "platforms": ["grok"]
}
```

绑定一个依赖完整的源，然后注册、审核并应用：

```bash
skills-audit workspace source add grok-baseline --kind local --root /sources/package \
  --include skills --include templates --require-file templates/report.md \
  --entry review=skills/review --platform grok
skills-audit workspace register grok-project --environment laptop \
  --path /work/project --declaration /work/project/skills-auditor.workspace.json
skills-audit workspace plan grok-project --plan-out grok-plan.json
skills-audit workspace apply grok-plan.json --approve-plan-id REVIEWED_PLAN_ID
skills-audit workspace verify grok-project --native grok
```

可移植的源定义可以提交到声明的 `sources`，如[工作区管理](workspace-management.md)中所述。Git 固定、本地内容快照、精确计划批准、依赖布局、逆向计划和替换恢复与其他主机使用相同的生命周期。旧版
`integrate --target grok` 和 `--target grok@global` 也受支持。

对于已注册的现有工作区，需明确将 `grok` 添加到其平台列表中，并在规划前再次注册相同的工作区 ID/路径。注册可以添加平台，同时保留现有的安装身份。它不能移除根目录、重新绑定目录或静默重用不同的实例。

## 发现与配置

主要项目入口是 `.grok/skills/NAME`。用户注册在设置了
`$GROK_HOME/skills` 时使用 `GROK_HOME` ，否则使用 `~/.grok/skills`.
`GROK_HOME` 必须是绝对路径以进行托管发现。用户、项目和父仓库根目录包括 Grok 以及 Agent/Cursor/Claude 兼容根目录。

审计器从所有者本地的 Grok 用户、项目和托管配置层读取明确的 `[skills].paths` ，不启动钩子、MCP 或插件。额外路径必须是绝对路径。冲突的别名、损坏的链接和格式错误的配置会阻止规划。文件路径和配置哈希保留在私有目标计划中；配置内容不会复制到发布版本中。审查后根目录或配置哈希的更改会使该计划在激活前失效。Python 3.11+ 使用
`tomllib`；Python 3.9/3.10 安装声明的 `tomli` 兼容依赖。



## 原生核验与待验收项



`workspace verify --native grok` 调用明确的 `grok` 可执行文件并带有
`--no-auto-update ... inspect --json`。它检查返回的 Grok 合约，并将发现的 Skill 身份和规范路径与活动托管条目进行比较，然后实际读取这些文件。不可用、模糊或被遮蔽的结果保持未验证状态。不返回原始本地配置或认证输出。本地发现缺口不会撤销其他健康的文件系统批准；明确请求的组合验证仍然失败。

结果级别为 `catalog_and_reads`。它不声明模型遵循了 Skill、读取了必需的模板或完成了有用的操作。新的本地会话必须单独执行这些有界检查。项目信任也很重要：测试的 Grok 1.0.70 版本会从不受信任目录的目录中省略项目 Skills。审计器绝不会更改本地文件夹信任、钩子信任、登录或插件设置以使验证通过。明确配置的用户 Skill 路径可以独立发现；报告保留 `project_trusted: false`。

用于隔离发现的官方 1.0.70 二进制文件私下保留用于接受。它不会替换全局可执行文件或借用其他客户端的凭据。在本地认证和任何必需的项目信任由其所有者完成之前，不会声明任何成功的经过认证的 Grok 模型操作。



## 可执行文件身份和客户端更新

官方安装程序可以不同方式路由通用的 `agent` 命令。Cursor 安装程序的研究副本包含 Grok 主机切换处理，而 Grok 安装程序创建了 `grok` 和 `agent` 链接并支持 Cursor 切换记录。
名为 `agent` 的可执行文件因此不足以证明已安装 Cursor。审计器状态现在需要明确的 `cursor-agent` 命令。
命令存在仍仅表示可用性；本地接受必须确认实际运行的是哪个主机以及它发现了什么。

当前的 Cursor CLI 已在上一次迭代期间下载到私有隔离接受目录中。本提案不替换全局可执行文件、不重写通用别名、不转移账户令牌或执行本地登录。全局升级必须保留旧版本恢复以及 `agent`/`grok` 别名的实际当前所有者。
