# 技能协议与 API 参考

本页的接入、批准、核验与恢复流程适用于 **0.13.0 稳定版**。文末另列 0.14 开发版的协议关系检查。

根技能 [`SKILL.md`](../../SKILL.md) 是以计划优先的代理入口。CLI 和代理技能现在共享一个写入规则：更改技能定义或安装根需要明确的应用授权。

## 代理入口行为

每次调用根技能、维护子技能或技能追踪技能时，都会从[可选的捕获预检](../../SKILL.md#before-every-invocation-optional-skill-trace-preflight)开始。
禁用捕获时静默继续；启用捕获但缺失或证据过期时会报告，但不会阻塞普通审核。有关 CLI 合约，请参见[技能追踪控制和健康状态](skill-trace.md)。预检永远不会启用捕获或授予钩子信任。

通用的 `/skills-auditor` 调用根据操作者意图选择集成或维护。广泛的维护审核使用以下计划优先流水线：

1. 元数据修复预览。
2. 安装根审核。
3. 按内容哈希预览去重。
4. 平台路由预览和追踪捕获。
5. 追踪质量保证。
6. 可选同步预览。
7. 结束审核。

只有操作者明确要求应用更改，或设置了以下变量时，技能才会传入 `--apply`：

```bash
export SKILLS_AUDITOR_APPLY=1
```

`SKILLS_AUDITOR_DRY_RUN=1` 仍然是兼容性覆盖，并且始终抑制应用。即使已启用应用更改，删除操作仍需操作者明确授权。

## 宿主集成

对于向 Cursor、Claude Code、Codex 或自定义根的规范源提升，代理使用：

```bash
skills-audit integrate --source <root> --target <environment>
skills-audit apply <reviewed-plan.json>
skills-audit verify <receipt.json>
```

应用步骤从不从通用集成请求中推断。有关架构、前提条件和退出代码，请参见
[integration-contract.md](integration-contract.md)。

## 管理版本和恢复

对于稳定的活动字节、持久失效或管理安装的恢复，请使用
`skills-audit lifecycle` 和 [管理合约](managed-lifecycle.md)。候选编辑不会更改活动快照。每次安装/版本更改都需要审核后的确切保存计划 ID；
维护 `SKILLS_AUDITOR_APPLY` 默认值不能替代该批准。

程序核心是 `skills_auditor.lifecycle.engine.Manager(project_root)`：
`plan`, `apply`, `verify`, `recover`, `get_installation`, `list_installations`, `get_skill`
和 `inspect_transaction`。对于必须不初始化状态的读取器，请使用 `create=False`，
完成后关闭 `manager.repository`。对于不受信任的已保存输入，优先使用 CLI JSON：
其加载器在执行前会拒绝重复键、非普通文件和超大负载。

`skills_auditor.lifecycle.status.read_status` 是纯缓存读取；
`preflight(..., refresh=True)` 观察当前完整性并返回继续/警告/阻止。
本地核验记录和授权提交在派生状态发布之前，
因此，即使派生状态发布失败，已记录的拒绝结果仍会保留。宿主负责实际调用预检并尊重其结果。

其他本地 API 共享该管理器和仓库：

| 模块 | 入口点和边界 |
| --- | --- |
| `lifecycle.batch.BatchManager` | `plan`, `apply`, `inspect`, `recover`, `plan_compensation`；显式父级批准，确定性子级和单独批准的逆向计划 |
| `lifecycle.incidents` | `list_incidents`, `get_incident`, `investigate`, `append_note`, `resolve`, `supersede`；有限的历史证据和显式分析/处置，绝不隐式重新授权 |
| `lifecycle.invocation` | `select`, `plan_override`, `apply_override`, `get_override`, `revoke_override`；当前批准快照选择，有限的显式陈旧例外和持久审计 |
| `lifecycle.retention` | `plan_retention`, `apply_retention`, `recover_retention`；单独批准的证据过期，参考感知隔离/恢复和显式不可逆清除 |

观察和调查可以追加证据；它们不是静默安装更改。
操作员编写的注释和处置必须明确请求，保持有限并保留先前事件。
没有任何 API 将本地参与者/工具标签视为经过身份验证的身份。
调用决策仅在允许使用时提供路径，且绝不执行技能本身。

## 子技能

分层维护指令位于 [`skills/`](../../skills/README.md) 下：

- `discover`：检查根目录和可选的 Git 漂移。
- `dedup`：合并相同哈希。
- `route`：选择平台变体并保留痕迹。
- `traces`：验证路由状态转换。
- `sync`：维护遗留映射/发现工作流。
- `close`：确认结束状态。

独立的 [技能追踪插件](skill-trace.md) 捕获宿主运行时事件。其捕获健康检查也在直接调用的维护子技能之前运行。

## CLI 入口

```bash
skills-audit --help
python3 -m skills_auditor --help
python3 scripts/skills_audit.py --help
```

## 执行账本

账本是委托维护的可选兼容层。它们不替代集成计划、回执、托管事务日志、路由跟踪或传感器日志。

- 模式： `skills-auditor-ledger/v1`.
- 默认路径： `.skills-auditor-local/ledgers/<run-id>.json`.
- 资源类别： `skill-run`, `subagent-run`, `trace`, `artifact`, `external-resource`.
- 状态： `active`, `completed`, `preserved`, `handoff`, `blocked`, `failed`。

将计划和回执文件作为 `artifact` 资源按定位器记录。将路由状态机文件记录为 `trace` 资源。 `ledger-check` 更新账本的 `checks` 区块。

## 配置参考

- [`config/skills-auditor.integration.example.json`](../../config/skills-auditor.integration.example.json)
- [`config/skills-auditor.pipeline.example.env`](../../config/skills-auditor.pipeline.example.env)
- [`config/discovery-profile.multisource.example.json`](../../config/discovery-profile.multisource.example.json)
- [`config/discovery-profile.gstack-multiplatform.example.json`](../../config/discovery-profile.gstack-multiplatform.example.json)
- [`config/sources.example.json`](../../config/sources.example.json)

## 检查协议关系

> **仅限 0.14.0.dev0。** 0.13.0 的安装包没有顶层或生命周期下的 `protocol` 子命令。

`skills-audit protocol SKILL.md` 打印版本化的 JSON 报告。使用 `--kind`明确选择主机格式。要检查已安装或历史版本的声明，请使用 `skills-audit lifecycle --project-root PROJECT protocol VERSION_ID`。参见[协议研究与证据合同](https://github.com/ERerGB/skills-auditor/blob/b7362919e7dd71321604d444294265388d3f40d4/docs/skill-entry-topology.md#可执行的关系报告)和[报告模式](https://github.com/ERerGB/skills-auditor/blob/b7362919e7dd71321604d444294265388d3f40d4/skills_auditor/schemas/protocol-relations-v1.schema.json).
