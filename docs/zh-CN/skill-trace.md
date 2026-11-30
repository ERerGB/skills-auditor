# Skill Trace 的用途与运行机制

技能追踪是 Skills Auditor 的可选 Codex 插件，用于收集本地运行时证据。原始的[架构提案](../../doc/sensor-plugin-architecture.md)将捕获、规范技能身份映射和最终控制器动作分离开来。

## 目的与当前效果

其目的是回答哪个任务和工具访问了某个技能路径，提供仅凭文件系统清单无法提供的证据。随附插件注册了四个处理器：

| 处理器 | 当前效果 |
| --- | --- |
| `SessionStart` | 记录会话边界 |
| `PreToolUse` | 记录工具请求及可识别时推断的路径 |
| `PostToolUse` | 记录工具后事件及是否存在响应 |
| `Stop` | 记录回合停止；这不是会话结束信号 |

启用时，包装器使用共享传感器核心规范化负载，并将 JSONL 追加到任务工作区的 `.skills-auditor-local/sensors/<UTC-date>/codex.jsonl`。事件包括时间、任务 ID、当前工作目录、工具/调用标识符、推断的技能路径和简洁元数据。适配器不存储原始提示、完整工具输入和工具输出体。路径和任务元数据仍需与其他本地开发日志同等谨慎处理。此捕获路径无网络上传。处理器匹配所有工具，因此日志也包含非技能工具事件。

`audit-sensor-logs` 验证记录并报告计数器。 `aggregate-sensor-claims` 将证据分组为带置信度评级的声明。这些仅用于报告。插件不更改提示、不选择技能、不阻止工具调用、不修复文件、不同步定义，也不实现转录监视器。默认捕获不解析符号链接或哈希观察文件；这些是显式适配器选项。失败时报告到 stderr 并返回成功，以避免阻塞宿主任务。

## 证据限制

文件访问并不证明模型遵循了技能、正确选择了技能或改进了结果。工具前事件描述尝试，而非成功读取。仅凭工具后元数据不能进行语义成功评估。路径解析器故意有限：简单读取可被识别，复杂的 shell 命令可能被遗漏，一次负载最多产生一个路径。置信度标签描述证据相关性，而非模型正确性。

钩子健康检查同样报告最近捕获的证据，而非安全证明或 Codex 有效信任策略的权威读取。当前信任和每个处理器启用状态仍可在 Codex CLI `/hooks` 中查看。检查器不写入任何合成探针。

## 独立预检

每次审计器/追踪技能调用均从 `skills-audit skill-trace check` 开始，独立于 Codex 调度此插件钩子。普通和托管生命周期 CLI 命令在当前 Codex 任务 ID 可用时也会运行此检查一次。可选收集器无法在宿主拒绝执行钩子时从内部可靠诊断自身缺失。

| 状态 | 含义与操作 |
| --- | --- |
| `disabled` | 捕获关闭；继续静默审计或检查现有日志 |
| `healthy` | 最近插件 `PreToolUse` 和 `PostToolUse` 写入匹配此任务和当前工作目录 |
| `unverified` | 无匹配证据或无任务 ID；检查安装、信任、运行器和日志根目录 |
| `stale` | 存在部分匹配证据，但无最近完整的前/后工具对；重复真实工具调用并检查缺失的处理器 |
| `error` | 设置或日志无法读取；检查报告的路径/错误 |

检查器仅读取今天和昨天 Codex 传感器文件的最后 256 KiB。它要求五分钟内包含两个工具阶段，并且对于持久设置，要求在最新偏好更改之后。仅有会话开始证据、旧会话、其他目录、未标记的手动记录、未来时间戳和 `--dry-run` 输出均无法使其健康。会话开始和停止的观察包含在 JSON 诊断中，但在活动回合期间不要求最近。此检查针对主工具捕获路径，而非覆盖每个工具或每个生命周期处理器。

诊断输入必须是常规文件；指向常规文件的符号链接仍然受支持。输入在支持的情况下以非阻塞方式打开，并通过其打开的描述符进行检查，因此 FIFO 在预检期间不会等待写入者。设置限制为 64 KiB，部分传感器行丢弃保持在尾部限制内。被拒绝的输入产生 `error`，而非健康捕获。这些是字节和文件类型限制，而非针对缓慢或无响应文件系统的实际时间截止。

显式 `check` 退出 `0` 表示禁用/健康， `1` 表示未核验/过期， `2` 表示读取/配置错误。 `status` 退出 `0` 表示诊断状态， `2` 表示错误。自动 CLI 预检在标准错误输出警告，但不改变请求命令的标准输出或退出状态。代理报告一次捕获间隙后继续正常工作；它从不将间隙解释为零技能使用。

## 显式管理的诊断记录

管理的生命周期完整性/授权、宿主钩子信任、捕获偏好和捕获健康是独立的权限。健康捕获从不授予技能权限；缺失或失败的捕获从不撤销权限。这些生命周期命令均不编辑捕获设置、宿主信任或宿主范围的钩子功能标志。

要在现有管理项目中保留有界观察，然后显式附加：

```bash
skills-audit lifecycle --project-root /managed-project capture-evidence \
  --evidence-id CAPTURE_ID --log-dir ./task-logs --actor local-reviewer --tool investigation
skills-audit lifecycle --project-root /managed-project inspect capture-evidence CAPTURE_ID
skills-audit lifecycle --project-root /managed-project append-note INCIDENT_ID \
  --text "Optional capture diagnostic; no Skill-use or remediation claim." \
  --evidence-ref capture-evidence:CAPTURE_ID --actor local-reviewer --tool investigation
skills-audit lifecycle --project-root /managed-project investigate INCIDENT_ID
```

相对日志路径即使在 `--project-root` 指定另一个项目时仍保持相对于任务当前工作目录。
记录区分托管所有者、任务当前工作目录/会话和日志根目录；另一个任务的健康
捕获并不证明特定托管技能已被读取。快照包含允许列表中的
健康/偏好元数据和观察到的钩子时间戳，而非原始传感器行、工具输入或
输出、提示、任意错误或证据命名的文件。主机信任始终是
`unverified`。路径和标识符仍可能是私有的。

记录和完成事件一起提交。证据 ID 是精确的作用域重试键：
重复相同请求会返回其原始观察结果而不重新采样。读取器拒绝
缺失、格式错误、外来或不一致的记录，且绝不解引用其存储的路径。
调查仅返回去重的 `capture_evidence` 仅针对其当前页面（最多 50 个事件，
每条笔记 20 个引用和 1000 条捕获记录），而非无限制的传感器日志搜索。请参阅
[托管调查合同](managed-lifecycle.md#optional-capture-evidence) 了解保留、
模式兼容性和输出限制。捕获记录是诊断叶节点，没有有效载荷
保留根，不能替代验证或解决事件为已修复。

## 安装和控制

请遵循 [插件安装指南](install.md#optional-skill-trace-plugin) 了解本地
市场、显式捕获选择、用户级信任审核、升级和验证步骤。
插件特定的 JSON 偏好设置绝不编辑 Codex `config.toml`、受信任哈希或全局
钩子功能标志。独立收集器默认关闭；启用捕获和信任处理程序
两者都必需。禁用捕获会保留历史记录和所有普通 Skills Auditor 命令。

如果事件缺失，请参阅 [捕获故障排除](troubleshooting.md#skill-trace-captures-no-events)。
返回 [README 概览](../../README.md#optional-skill-trace) 作为操作入口。

## 显式项目资源作用域

Skill Trace 0.4.1 与 Skills Auditor 0.12.1 添加了 `skills-audit skill-trace scope` 用于
显式项目/环境绑定上下文和私有资源。请参阅
[资源作用域合同](resource-scopes.md) 了解注册、无回退行为、
私有状态所有权和解析器的执行限制。此操作
独立于钩子捕获；仅安装插件并不能隔离任意
技能或工具读取。作用域决策证据是一个单独的可选流。
