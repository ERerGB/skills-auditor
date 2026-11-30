# 故障排查

## 未找到 `skills-audit`

请激活虚拟环境或从检出目录运行：

```bash
source .venv/bin/activate
python3 scripts/skills_audit.py --help
```

## 集成报告 `missing_sources` 或 `missing_targets`

明确传递双方参数：

```bash
skills-audit integrate --source canonical/skills --target codex
```

或者将 `sources` 和 `targets` 添加到仓库 `skills-auditor.json`。

## 集成报告 `target_inside_source`

高级事务拒绝其规范源根包含的目标。使用精确的源，例如 `canonical/skills`，位于安装根之外。

`source_inside_target` 是相反情况：规范源位于安装根内，可能被误认为是替换的条目。将规范树移出该命名空间。如果报告了 `overlapping_targets`，请选择彼此不包含的目标根。

## 应用报告 `stale_plan`

已审核的源树哈希、受影响的目标条目或保留的归档目标发生了变化。如果初始预检拒绝了计划，则不会启动任何应用操作。相同错误也可能在稍后的每个操作检查中出现，此时早期操作已完成。保留任何失败的回执，并在生成和审核新计划之前核验计划的目标根和归档路径：

```bash
skills-audit integrate --config skills-auditor.json
```

不要编辑 `plan_id` 以绕过检查。

## 应用计划后收到失败回执

一些较早的操作可能在 I/O 失败或后续的 `stale_plan` 检查之前已经完成。它们不会自动撤销。请保留失败的回执和原始计划，检查 `results`，并在准备新计划之前审核计划中的每个目标根和保留的归档。

`results` 仅包含已完成且通过后续操作检查的操作。它不是预写日志：空列表并不证明没有发生文件系统更改，且未列出的操作可能在验证失败前更改了其目标。回执写入失败和进程中断可能根本不会留下新的回执。不要盲目重试或删除并发用户的条目；请先确定实际的源、链接和归档状态。

## 验证失败

从 JSON 中读取失败的检查：

```bash
skills-audit verify <receipt.json> --format json
```

`target_link` 表示已安装的条目已移动或被替换。`source_tree` 表示应用后规范技能树发生了变化。请生成一个新计划，而不是编辑回执。

## 元数据验证失败

预览支持的修复：

```bash
skills-audit metadata-repair --platform codex --skills-dir .agents/skills
```

不支持的格式错误的前置内容需要手动修正。

## 符号链接已损坏

检查规范仓库是否已移动，然后重新运行审核：

```bash
skills-audit audit --skills-dir "$HOME/.cursor/skills"
```

## 仓库未提交更改的计数与预期不同

`dirty_count` 是整个仓库范围的。 `skill_dirty_count` 限定在已解析的技能目录内，
因此无关的单仓库更改可能使技能本身保持干净。

## Skill Trace 未捕获任何事件

运行 `skills-audit skill-trace status` 在受影响的 Codex 任务内查看有效的捕获
设置、其来源和健康状况。使用 `--format json` 查看任务 ID、日志根目录和观察到的处理程序。

- `disabled`：捕获被故意关闭。如果你需要它，请遵循
  [启用和信任步骤](install.md#optional-skill-trace-plugin)。环境覆盖
  可以优先于保存的偏好设置； `status` 标识该来源。
- `unverified` 或 `stale`：检查 Codex CLI 中**此插件**的四个处理程序 `/hooks`，使用
  与桌面应用相同的用户和 `CODEX_HOME` 。检查已安装更新的插件，其当前定义是否被信任和启用。然后使用[安装指南](install.md#install-the-plugin-and-its-python-core).
- `error`：检查消息中指定的设置或日志路径是否存在无效内容或访问失败。该检查不会自动修复这些文件或更改信任。

安装或钩子更新后，启动一个新的任务，执行真实的本地文件读取，然后运行
`skills-audit skill-trace check` 在单独的工具调用中，以确保之前的后工具钩子已完成。
从外部终端，在任务目录中运行并传递 `--session-id <task-id>`。
旧日志、仅有的会话开始证据以及手动脚本冒烟测试无法确定健康状况。
在调查期间，普通审计仍然可用。请参阅
[健康状态协议](skill-trace.md#independent-preflight)，了解证据限制和退出代码。

## 退出代码

对于 `integrate`, `apply`和 `verify`, `0` 表示命令成功， `2` 表示输入无效，和 `3`
表示协议失败。旧版原语保留其文档中指定的命令特定门控。

## 托管安装处于警告、阻止或未知状态

请使用所属项目和稳定的安装 ID，而非猜测的当前名称：

```bash
skills-audit lifecycle --project-root /project status INSTALLATION_ID --format json
skills-audit lifecycle --project-root /project preflight INSTALLATION_ID --format json
```

状态显示缓存的证据；预检默认重新核验。关于过期证据的警告并不表示新的批准。缺失状态报告为未知，绝不会默默初始化为健康安装。托管退出码 `4` 表示过期计划或过期证据警告；`3` 表示阻塞或失败。这些代码不替代传统命令特定的退出码。

| 证据 | 下一步调查 |
| --- | --- |
| `snapshot_tree` | 比较预期/实际哈希值和读取错误；不要直接编辑存储的快照 |
| `target_link` | 检查预期与实际目标状态；保留其他写入者的条目 |
| `receipt_record`, `transaction_record`, `grant_binding` | 检查关联的历史记录和当前授权；不要伪造替代回执 |
| `verification_incomplete`, `status_invalid`, `never_verified` | 检查先前的核验/交易证据，然后获取新的完整核验 |
| `lock_contended` | 识别协作写入者；不要删除其锁文件以强制重试 |

仅恢复托管目标的字节并不恢复批准。仅通过新审核、明确批准的计划进行续期或回滚。如果目标是外部的，变更计划前需解决其所有权；自动覆盖是故意拒绝的。

## 受管事务中途停止

```bash
skills-audit lifecycle --project-root /project inspect transaction TRANSACTION_ID
skills-audit lifecycle --project-root /project recover TRANSACTION_ID --mode inspect
```

在选择明确批准的简历或补偿之前，检查各个步骤和当前路径。早期的指针更改可能已经发生，但尚未完成回执。旧的成功回执是历史证据，而不是绕过后续失效或安装版本更改的捷径。完成的事务需要新的逆向计划，而不是未完成事务的补偿。参见[托管恢复](managed-lifecycle.md#failure-and-recovery)。

## 复制工作区到容器后技能消失

绝对符号链接保留其原始宿主路径。指向`/Users/...`的链接在Linux宿主上无法读取，除非该确切目标存在。首先将完整所需的源布局交付到目标，然后使用[锁定交付工作流](vendir-integration.md)在那里重新生成注册和回执。不要复制宿主的注册或回执。

`integrate`和`sync-discover`会拒绝不可用的源链接，而不是默默省略技能。`audit`报告损坏的安装链接并退出`3`；它无法从缺失路径推断权威替代。使用明确选择的、目标本地的源进行修复。

核验`skills/list`的发现和技能及其依赖项的实际沙箱读取。仅成功的文件回执并不能证明运行中的代理能够使用该技能。
