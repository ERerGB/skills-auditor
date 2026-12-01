# 管理技能版本与恢复

当编辑候选项时，必须确保不更改宿主当前使用的字节，或者当您需要持久授权和明确的崩溃恢复时，请使用管理生命周期。传统的 [`integrate/apply/verify` 合约](integration-contract.md) 仍然可用且未更改。现有安装不会被静默迁移。

这是一个本地 Linux/macOS 文件系统协议，而非技能执行沙箱。单个指针替换是原子的；文件系统效果和状态数据库是分开的持久步骤。宿主根之间的移动是可恢复的序列，而非全局原子事务。不支持网络文件系统和分布式宿主协调的保证。

## 身份和授权

| 记录 | 含义 |
| --- | --- |
| 技能 | 稳定身份，独立于目录或显示名称 |
| 版本 | 技能内的内容身份及其首次记录的来源；后续采用保持其自己的精确计划 |
| 安装 | 稳定身份、目标路径、选定版本和生命周期状态 |
| 授权 | 对精确计划、版本、目标和安装代的明确批准 |
| 事务 | 持久意图、单个步骤状态、错误和恢复证据 |
| 回执 | 已完成事务的证据，不是当前健康状态的证明 |
| 核验 | 某一时点的完整性和授权观察 |
| 状态 | 派生的宿主无关投影，包括观察时长和下一步动作 |
| 事件 | 持久失败签名、观察历史、调查笔记和解决证据 |

在编辑候选项进入 H2 时，已授权的 H1 快照保持激活状态。规划 H2 不会授权或激活它。一旦失败的活动核验使授权失效，恢复 H1 的字节不会续期该授权。显式撤销也会在后续成功的完整性检查中继续有效。请审查并批准新的事务以建立新的授权。

版本 ID 绑定技能身份、源代码树哈希、规范化快照哈希和规范化版本。源路径、计划时间、操作和采用父项不属于该内容键。因此，一个技能的两个安装可以采用来自独立审核计划的相同内容，包括不同的源路径或先前版本。

可选的 `plan --entrypoint skills/alpha` 选择完整源包内的相对技能目录。整个树，包括声明的外部辅助/模板，保持在不可变快照中。非默认入口点参与版本身份；省略的入口点保留现有的 v1 行为。

第一个提交的版本记录保留其原始 `source`, `created_at`, `parent_version_id` 和 `provenance`。后续采用不会重写该来源，包括迁移传统安装时。其自身精确保存的事务计划记录当前源、操作、传统回执（如有）以及前后选择。请阅读该计划以了解采用历史，而非假设版本的来源描述了每个安装。快照存储还可以在不同技能间去重相同的规范化字节，而不合并它们的身份或谱系。计划仍绑定其精确审核内容和所有特定出现的操作数。

## 首次受管安装

准备包含 `SKILL.md` 的候选树，并创建精确目标的父目录。源、安装目标和管理状态必须互不重叠。命令行提供的路径从调用的工作目录解析；`--project-root` 选择状态所有者，而非每个参数的隐式基础。

```bash
skills-audit lifecycle --project-root /project plan install \
  --source /project/candidates/alpha \
  --target /project/hosts/codex/alpha \
  --plan-out /project/install-alpha.plan.json --format json
```

审核已保存的文件，包括前后状态、源和快照哈希、目标路径及操作。将下方的`REVIEWED_PLAN_ID`替换为该已审核文件中的准确`plan_id`。仅保存计划并不授权执行应用操作。

```bash
skills-audit lifecycle --project-root /project apply /project/install-alpha.plan.json \
  --approve-plan-id REVIEWED_PLAN_ID --format json
skills-audit lifecycle --project-root /project verify INSTALLATION_ID --format json
skills-audit lifecycle --project-root /project preflight INSTALLATION_ID
```

使用返回的`installation_id`进行后续操作。可选
`--transaction-id` 提供调用者的稳定幂等键。使用不同计划重复该键将被拒绝；中断的工作需要显式恢复。重试已完成的事务会检查当前证据和状态，因此历史成功不能默默覆盖后续更新或失效。该重试观察到的活动状态失败使用与核验相同的持久拒绝机制；仅修复字节并不使重试有效。

计划输出必须保持在候选树、管理状态和安装条目之外。规划可以初始化本地状态，记录活动状态完整性观察或拒绝，并保存请求的工件。它不会更改宿主指针或候选文件，不会激活版本，也不会授予批准。候选检查失败和无关的目标冲突不会使完整的活动版本失效。显式撤销不需要内容检查。JSON 输入大小有限制，必须是常规文件，且拒绝重复键和非有限数字。

## 受控变更

以下每个操作均先规划，然后以其精确的计划 ID 应用。

| 操作 | 影响 |
| --- | --- |
| `install` | 创建新的安装身份并激活已批准的快照 |
| `install-retained` | 在新的安装身份和新授权下安装显式选择的保留版本 |
| `update`, `edit` | 采用替换候选树；绝不就地编辑存储的快照 |
| `rename` | 更改安装的显示名称，保持其身份不变 |
| `move` | 激活目标，然后移除拥有的旧指针；两个步骤均有日志记录 |
| `disable`, `archive` | 移除拥有的指针并保留版本/历史以供显式启用 |
| `enable` | 核验保留字节并发布新批准的活动安装 |
| `uninstall` | 移除拥有的指针；保留终端历史安装记录 |
| `renew` | 对未更改的选中字节发布新批准，无需重建匹配指针 |
| `revoke` | 持久化拒绝，无需可读目标内容；不擦除有效负载 |
| `rollback` | 选择显式保留版本并发布新批准；绝不复活旧授权 |
| `migrate` | 核验遗留回执并显式转换其精确的干净源/目标对 |

例如，`plan update` 需要 `--installation-id` 和 `--source`；`plan move` 需要 `--installation-id` 和新的 `--target`；`plan rollback` 需要 `--installation-id` 和 `--version-id`。使用 `lifecycle plan --help` 作为完整参数面。未安装的身份为历史身份：后续安装获得新身份，而非假装卸载未发生。

`edit` 操作管理编辑候选的提升。它不会拦截任意编辑器写入或自动修改源元数据。破坏性有效负载清理与禁用、归档和卸载分开。

## 快照与存储

状态存储在所选项目下的 `.skills-auditor-local/lifecycle/` 中。SQLite 存储带校验和的记录和追加式事件历史。新存储在无覆盖发布前初始化于私有暂存数据库；只读状态和检查不会初始化缺失状态，且拒绝损坏的现有数据库。具备创建能力的命令可初始化缺失数据库，但这不会恢复丢失的安装身份或批准历史。缺失的历史身份保持未知，无法通过预检。如果数据库丢失，请保留存储和目标，并从可信备份恢复状态；不要将新空注册表解释为恢复。

有效载荷在发布到 `store/sha256/<snapshot-hash>/tree` 之前会被分阶段处理、哈希并同步。常规文件和目录会丢失写权限位，但保留读取/执行语义。记录同时保留源哈希和规范化快照哈希；规范化不会修改源文件。支持的符号链接权限位会被保留，但不会跟随其目标。允许安全的相对内部链接；绝对链接、越界链接、悬挂链接、循环链接及特殊文件会被拒绝。快照副本不会创建指向候选树的硬链接。

只读权限是防止意外写入的保护措施，而非针对同一用户或特权写入者的安全边界。使用前请核验。请勿移动、编辑、替换或手动修剪 state/store 目录。项目状态目录若被移动或重新定位到协议之外，则不属于支持的迁移方式。

## 失败与恢复

意图在指针生效之前是持久的。每个步骤区分待处理、意图、完成和补偿进度。完成的回执仅在其安装/授权结果确认后才被提交。如果进程在指针变更与该提交之间停止，指针可能已经暴露出完整的新字节，而事务仍需恢复；这并非错误的完成回执。

```bash
skills-audit lifecycle --project-root /project inspect transaction TRANSACTION_ID
skills-audit lifecycle --project-root /project recover TRANSACTION_ID --mode inspect
skills-audit lifecycle --project-root /project recover TRANSACTION_ID --mode resume \
  --approve-plan-id REVIEWED_PLAN_ID
```

选择 `--mode compensate` 并获得相同的显式计划批准，以恢复未完成工作的拥有的前状态。补偿不会重新创建原始的符号链接 inode，不会覆盖外来条目，也不会恢复已失效的授权。已完成的工作则需要新审核的逆向操作或回滚计划。部分恢复仍然可检查，且可能本身需要另一次恢复。当所有拥有的指针均已处于其前状态时，显式补偿可以取消未完成的工作而无需重建它们。这是取消操作，而非证明旧负载是健康的：观察到的损坏仍被拒绝，且新的修复仍需批准。实际上恢复旧指针需要有效的保留快照；补偿永远不会安装已知损坏的旧字节。

一旦事务已持久记录 `snapshot_ready: true`，恢复将使用那些已批准的快照字节，而不是采用随后编辑的候选版本。在该就绪记录之前，包括快照发布后但记录提交前的崩溃，恢复仍需精确的已审核源。更改或缺失的源必须由其所有者恢复或通过显式补偿未完成的工作；绝不会被静默替代。可读状态/存储、完整的必需保留字节和无冲突的目标所有权仍是恢复的前提条件。在不确定的日志或回执写入后重试前请先检查。保留临时工件，直到事务和所有权被理解；缺失的回执并不证明没有文件系统影响。

带有事务或批处理引用的文本错误包含一个项目范围的只读检查命令。如果写入失败日志也失败，结构化错误将保留两个失败和恢复 ID。选择恢复或补偿前请检查该 ID；不确定的响应绝不授权重放效果或永久删除。

如果进程在返回其生成的 ID 之前退出，可在原项目中发现未完成的工作，无需安装记录：

```bash
skills-audit lifecycle --project-root '/project with spaces' list --pending \
  --limit 50 --format json
```

结果列出核心 `transaction`、父级/逆向 `batch` 和 `retention-transaction` 意图及其 ID、状态、已批准计划 ID 和只读 `inspection` 操作。核心子项包含父级引用；批次包含确定性的子项引用，这些引用可能早于子项自身的 WAL。这些是不同的记录，而非重复授权。已完成和已补偿的工作被排除在外。新拒绝的计划/应用请求报告原始未完成 ID，而不是创建无关的恢复任务。

分页默认显示 50 条条目，接受 1–100 条。当 `has_more` 为真时，在下一次对同一项目的请求中，将 `continuation.after_kind` 和 `continuation.after_id` 作为 `--after-kind` 和 `--after-id` 传递。排序依据种类/ID，而非执行时间。发现记录的获取和输出页面是有界的，但定位未完成工作和验证父级/历史证明可能会扫描元数据并加载现有事件流。总 I/O 和内存依赖于该历史；这不是常量资源的发现。列表及其检查操作不会读取候选负载，不会初始化缺失状态，也不会自动选择恢复。缺失/损坏状态视为错误，而非空的健康目录。阶段和核验栅栏保留其现有诊断；此视图不是全局文件系统审核。

锁序列化跨重叠物理目标父级的协作写入者，包括独立项目存储。锁文件是持久的，不能删除以绕过争用。非协作文件系统写入者仍不在此协调保证范围内；检测到的外来状态会被保留并报告。

在同一项目注册表内，新变更不能取代同一安装或重叠管理目标的未完成事务。检查返回的恢复 ID，先显式恢复或补偿，然后生成新的计划。此保留也适用于未完成的父批次，直到其第一个子项开始。显式撤销仍然可用；它拒绝批准，绝不默默恢复旧工作。后续补偿必须保留该撤销及其证据，而非恢复旧授权。独立项目注册表共享活动目标锁，而非分布式待处理事务目录；崩溃后，另一个项目的外来状态仍须保留，而非被恢复覆盖。

## 多安装批次

批次将 1–50 个已保存的子计划分组于一个项目注册表中。子项必须使用不同的安装身份和不重叠的目标。它可以协调同一支持的本地文件系统上可访问的不同宿主目录；但不协调远程机器或合并独立项目注册表。对同一安装的连续更改需在每次前置操作后生成单独计划，而非通过批次猜测未来修订。

审查父级顺序及每个精确子计划。父级批准绑定整个已保存批次。所有子项前置条件在第一个效果前检查，然后父级预写记录提交，随后执行子项。每个子项具有确定性事务身份、自己的持久步骤和回执。若后续子项失败，先前完成的更改仍可见，父级报告需要恢复。跨安装无全有或全无的声明。

允许共享内容：两个相同技能的现有安装可独立计划采用 H2，并以任一已审核子项顺序应用两个计划。第一个提交的来源被保留；另一个子项的精确采用计划保持不变。共享技能或内容身份的冲突定义在第一个子项效果前被拒绝。崩溃后仅一个子项提交时，H2/H1 可合法可见；恢复时继续已保存的 H2 推出或遵循显式批准的逆向，绝不从部分状态发明新批准。

恢复操作需要对已记录的父计划进行明确批准，并验证已完成的子计划，而无需重放其效果。补偿操作需要一个新的逆向批处理计划及其自身的明确批准。它保守地恢复未完成的所属步骤，并将已完成操作的逆向表达为新的事务。例如，更新操作可以选择其保留的旧版本并赋予新的权限；撤销卸载操作使用`install-retained`与新的安装身份，而原始的卸载身份保持为历史记录。

逆向计划在其`uncompensated`列表中记录无法安全补偿的操作。完成可执行的逆向子计划并不意味着该列表为空。只有当所有必需的所属效果都已核验逆向后，原始父计划才被标记为已补偿；未解决的项目仍然可见。启动已批准的逆向操作会阻止原始父计划的前向恢复。切勿仅为完成批处理而恢复旧权限或覆盖外部数据。

完成状态是历史性的。如果A完成，逆向B完成，且后来新批准的逆向C补偿了B，则A和B都保留其原始的完成回执/事件。它们当前的`compensated`状态不会抹去之前完成的内容。历史检查和保留验证这些绑定的证明，而无需在合法清理后将历史负载保留在磁盘上。缺失或矛盾的证明仍会阻止操作。

补偿链限制为最多50个批次。超过该限制的逆向操作会在新的逆向意图或宿主效果之前被`batch_history_limit`拒绝。现有的祖先仍可被检查；普通的新审核生命周期操作仍然可用。此限制并不意味着可以删除历史记录或在引用验证中默默丢弃链条。

对于两个已保存的核心计划，先创建并审核父计划，然后再应用：

```bash
skills-audit lifecycle --project-root /project batch plan \
  /project/alpha.plan.json /project/beta.plan.json --plan-out /project/batch.plan.json
skills-audit lifecycle --project-root /project batch apply /project/batch.plan.json \
  --approve-plan-id REVIEWED_BATCH_PLAN_ID --batch-id reviewed-batch
skills-audit lifecycle --project-root /project batch inspect reviewed-batch
```

中断后，使用`batch resume reviewed-batch --approve-plan-id`和原始父计划ID。若选择补偿，则创建一个新计划：

```bash
skills-audit lifecycle --project-root /project batch compensate-plan reviewed-batch \
  --plan-out /project/inverse.plan.json
```

审查其逆操作和`uncompensated`项，然后使用`batch apply`与逆文件及其自身的精确计划ID。仅仅重用原始批次批准并不表示批准。

## 可见状态和使用时检查

`lifecycle status ID` 读取缓存的证据，而不检查候选项或初始化缺失状态。`[OK]`、`[WARN]` 和 `[BLOCK]` 区分新鲜有效的活动安装、陈旧证据以及拒绝/未知/非活动状态。新鲜度默认为300秒，与授权分开。

`lifecycle preflight ID` 默认执行新鲜核验。`--cached` 是显式缓存的诊断。核验从持久的进行中标记开始，然后提交其观察结果和任何拒绝，最后发布派生状态。中断的观察或失败的预测不得暴露陈旧的健康缓存；发布状态失败不能撤销已观察到的拒绝。未解决的观察绑定于其授权、版本和生成：后续的干净读取不能抹去同一授权的不确定性。显式续期的授权可以取代旧标记。观察开始前的普通锁竞争本身不撤销批准。

| 退出码 | 托管命令行含义 |
| --- | --- |
| `0` | 命令成功，或继续决策 |
| `2` | 参数无效、输入或机器契约错误 |
| `3` | 阻塞、未知、核验失败或需调查的操作 |
| `4` | 陈旧计划或陈旧证据警告；不视为成功应用 |

适配器可将状态呈现为图标或徽章。此契约不暗示任何IDE集成或持续监控。忽略预检的宿主仍可读取指针；技能审核器不执行或沙箱技能。

状态、嵌套预检/调用状态、调查页面和错误输出保留`project_root`。 `context_verified: false` 表示请求的项目已知，但其仓库上下文未建立；它不是已核验的所有者或健康安装。从另一个工作目录运行建议命令仍必须选择此明确项目。

状态建议和待检查操作提供shell引用的`command`、`argv` 和 `required_inputs`。适配器优先使用具体的`argv`；不要在空格处分割显示命令。当源、目标或其他输入缺失时，`argv` 为null，`required_inputs` 指明缺失字段：显示的命令是模板，而非可执行修复。提供输入或遵循诊断不表示批准计划。

## 调查与解决

核验失败在提交核心证据和拒绝后记录事件。状态提供事件ID和调查入口。写入派生事件失败不撤销拒绝。若发布失败，保留核验ID并检查/重试证据发布；不要将缺失事件解释为健康结果。

对同一安装、授权、版本和失败签名的重复观察共享事件。不同的预期/实际证据开启不同事件。时间戳、随机核验ID和偶发错误措辞不产生新签名。旧授权仍无效时的干净读取不会产生新的内容故障或关闭现有事件。

调查包包含白名单身份、预期/实际检查、回执/事务/核验引用、时间戳、本地操作员/工具标签及有限事件页。默认页面最多50条事件；游标继续从最旧到最新的历史，无需加载整个流。追加式笔记可链接现有记录供代理下一步调查。它们不会获取任意文件或收集提示、凭证或任意环境变量。操作员编写的笔记仍可能包含敏感文本：导出前请审查并保护项目状态目录。

修复需要新的明确批准的授权及其完整的回执、交易和该安装的清洁核验。仅恢复字节是不够的。历史解决方案即使在后续合法更新后仍保留其证明；这并不表示安装永远保持健康。明确的非修复处置或取代事件需要解释，且绝不改变授权。

使用失败核验/状态中的ID进入调查：

```bash
skills-audit lifecycle --project-root /project incidents --installation-id INSTALLATION_ID
skills-audit lifecycle --project-root /project investigate INCIDENT_ID --limit 50
skills-audit lifecycle --project-root /project append-note INCIDENT_ID \
  --text "Checked target ownership; waiting for explicit renewal review." \
  --evidence-ref verification:VERIFICATION_ID --actor local-reviewer --tool investigation
```

当数据包具有`has_more`时，将其`continuation.after_sequence`传递给下一个`investigate --after-sequence`调用。在经过明确批准的修复和新的清洁核验后，`resolve INCIDENT_ID --verification-id NEW_VERIFICATION_ID`记录该证明。或者，带有`--explanation`的明确`--disposition`记录非修复决策。`supersede INCIDENT_ID
REPLACEMENT_ID --explanation ...`链接相关的现有事件，而非修复。

### 可选的捕获证据

技能追踪捕获健康状况是一个独立的建议性维度。禁用、过时、未核验或错误的捕获不会使技能授权失效；健康的捕获不能授权被阻止的技能，证明语义技能的使用，或证明宿主信任其钩子。托管命令保留仅警告的捕获预检：标准错误可能发出警告，但命令的 JSON 标准输出和退出状态保持其现有含义。没有生命周期命令会更改捕获偏好或宿主钩子权限。

记录快照并将其与事件关联是明确的步骤：

```bash
skills-audit lifecycle --project-root /project capture-evidence \
  --evidence-id CAPTURE_ID --log-dir ./task-logs --actor local-reviewer --tool investigation
skills-audit lifecycle --project-root /project inspect capture-evidence CAPTURE_ID
skills-audit lifecycle --project-root /project append-note INCIDENT_ID \
  --text "Recorded optional task-local capture diagnostics; no remediation claimed." \
  --evidence-ref capture-evidence:CAPTURE_ID --actor local-reviewer --tool investigation
```

任务工作目录、管理项目和传感器日志根目录保持独立。这里的 `./task-logs` 是相对于调用任务的工作目录，而非 `/project`。存储在项目 A 中的任务 B 观察结果并不证明 A 中的技能已被读取。不可变快照保留这些上下文、观察时间/会话、偏好来源、允许列表的健康状态和钩子时间戳；宿主信任保持 `unverified`。它既不复制原始日志行，也不复制工具数据、提示、任意错误文本或引用文件。路径和 ID 仍可保持私密。使用相同证据 ID 的相同作用域重试会返回原始观察结果，而不会重新采样；请求变更则会冲突。

`investigate` 添加了可选的 `capture_evidence` 快照，用于返回事件页面中的引用，按证据 ID 去重。每条注释最多接受 20 个引用；每页最多包含 50 个事件和 1000 个不同的捕获记录。运行时限制每条规范 UTF-8 证据记录为 32 KiB，因此记录主体每页总计最多 32,768,000 字节（加上列表分隔符和事件/事故包装）；格式化输出可能更大。JSON Schema 约束字段和长度，而序列化字节上限是运行时检查，而非 JSON Schema 关键字。 `limits.evidence_refs_per_event` 和 `limits.capture_evidence_max_records` 暴露了这些上限。读取器验证本地所有权、不可变修订和持久完成证据，无需跟踪存储路径。缺失或不一致的记录会导致失败关闭，而非显示为健康诊断。这些是输出边界，而非历史证明验证的恒定 I/O 保证。缺少附加字段的旧调查文档仍然符合架构规范。

捕获证据不包含版本或快照负载引用。其附件不会解析事故，也不会更改事故现有的保留根；仍需显式事故解析/过期以释放这些根。诊断元数据在合法过期的负载被收集或清除后仍可读取。

## 调用选择和临时例外

调用适配器返回决策，并且仅在允许时返回当前批准的快照路径。它不执行技能。 `strict` 和 `last-known-good` 均保持活动的 H1 完整，而 H2 仍为未经批准的候选。两者均不会在活动内容失败后自动选择较旧的历史版本。此类版本变更需要新的已审核回滚计划和新的授权。

默认情况下，新的选择会进行核验。对于缓存证据， `strict` 阻止过时观察结果， `last-known-good` 返回警告但无可用路径。单独的显式批准覆盖仅可放弃此过时证据门槛。它绑定安装、版本、授权、目标、生成和已审核年龄限制，要求提供理由，并在计划创建后 1 到 3600 秒内过期。批准不会重置过期计时。撤销和每次实际使用都有持久审计证据；重试无法重新激活已撤销的例外。

即使是缓存的覆盖也会执行实时完整性检查。通过检查不会刷新旧观察结果的年龄。失败或中断使用与核验相同的持久拒绝/防护。未知、非活动、已撤销、损坏或绑定不同的状态无法被放弃。成功决策还需要持久审计记录。没有租约阻止不合作的写入者在选择后更改字节；宿主仍负责整合此门控。

优先选择实时使用时的决策：

```bash
skills-audit lifecycle --project-root /project invocation select INSTALLATION_ID --format json
```

仅当操作员故意选择有界过期缓存异常时：

```bash
skills-audit lifecycle --project-root /project invocation override-plan INSTALLATION_ID \
  --reason "Keep the reviewed cached observation for this bounded adapter use." \
  --ttl-seconds 300 --plan-out /project/override.plan.json
skills-audit lifecycle --project-root /project invocation override-apply /project/override.plan.json \
  --approve-plan-id REVIEWED_OVERRIDE_PLAN_ID
skills-audit lifecycle --project-root /project invocation select INSTALLATION_ID \
  --cached --override-id OVERRIDE_ID --format json
skills-audit lifecycle --project-root /project invocation override-revoke OVERRIDE_ID \
  --reason "The temporary exception has ended."
```

当缓存的证据未过期时，覆盖计划将被拒绝。如果您审核了一个非默认的 `--max-age-seconds`，则选择时使用相同的限制。成功的选择会报告覆盖是否实际被使用；它不会将过期证据重新标记为新鲜，也不会使不可读内容可用。

## 载荷保留与清理

卸载并不等同于删除。回执、事务、事件、备注和版本谱系仍然是历史证据。默认情况下，保留策略会保留每个技能最近的三个版本；显式的版本固定会增加被保留的载荷。活动、禁用和归档的安装、当前的审批证据、未解决的事件、未过期的回执/事件引用、活跃的覆盖和未完成的事务都会保护它们所引用的快照。未完成的父批次和逆批次即使在任何子事务存在之前，也会保护它们的前后引用。释放一个根节点不会释放另一个安装对相同内容的引用。已完成的元数据在批准的载荷过期和清除后仍可读取；它不会永远固定每个历史载荷。

清理是一系列独立的已审核计划：

1. `policy` 更改最近版本的保留或显式固定。省略字段则保留其设置；显式空的固定列表会清除固定。
2. `expire` 释放选定的历史回执/事件 **载荷保留** 引用。它不会删除那些记录或撤销当前安装。当前安装的回执和未解决的事件不能过期。
3. `collect` 重新检查引用和精确对象身份，然后将选定的无引用对象移动到同一文件系统的隔离区。这不会释放磁盘空间。暂存目录需要显式选择和非阻塞租约检查，以证明没有活跃的物化器拥有它们。
4. `restore` 仅当原始位置空闲时，将精确隔离对象移回。它不会安装版本或发出审批。
5. `purge` 在已审核的宽限期（默认七天）后，永久删除精确隔离库存，要求既有精确计划审批又有显式永久删除权限。清除是不可逆且永不可补偿的。

过期和策略预测会在释放引用前检查其已完成的审批证据。收集/清除会在效果边界重新检查引用，而不仅仅是在计划编写时。外部条目、不确定的所有权、内容变更或不可读状态都会阻止操作。

中断的收集可以恢复或显式补偿。已完成的收集则需要新的恢复计划。中断的恢复、策略和过期会恢复其精确批准的意图；它们不提供补偿。中断的清除保留每条目的意图和诚实的部分删除墓碑以供显式恢复；部分删除不会发布成功回执。请勿手动移除隔离区、暂存目录、锁或证据以绕过这些检查。

例如，检查一个针对精确无引用摘要的收集计划：

```bash
skills-audit lifecycle --project-root /project retention plan collect \
  --object-id SNAPSHOT_SHA256 --plan-out /project/collect.plan.json
skills-audit lifecycle --project-root /project retention apply /project/collect.plan.json \
  --approve-plan-id REVIEWED_COLLECTION_PLAN_ID
skills-audit lifecycle --project-root /project retention recover RETENTION_TRANSACTION_ID
```

`retention recover` 默认进行检查。恢复需要 `--mode resume` 和记录的精确计划 ID；补偿未完成的收集使用 `--mode
compensate`。稍后的 `retention plan restore --object-id QUARANTINE_ID` 会生成一个单独可审核的恢复计划。清除使用该隔离 ID，等待已审核的宽限期，并且 `retention apply` 还需要 `--permanent-delete`；普通计划批准本身不能删除有效负载。

## 传统变更保护

传统集成、元数据修复、同步、路由和去重写入器会在其首次生效前拒绝识别的托管存储路径和安装条目。这包括它们的计划/回执输出和整计划批处理。对托管变更请使用托管计划；不要通过较低级别的传统命令重试被拒绝的操作。

识别故意限制在现有注册表上下文、提供的路径及其项目祖先范围内。它不是全局文件系统扫描器或访问控制边界。属于无关项目的漂移普通文件在该项目注册表不在范围时可能无法识别。非托管的传统行为保持兼容。调用任何写入器时保持正确的项目上下文，切勿使用文件系统别名绕过托管拒绝。

## 机器接口与兼容性

随附的 [核心架构包](../../skills_auditor/schemas/lifecycle-core-v1.schema.json) 包含命名的 `$defs`，涵盖计划、步骤、版本、安装、授权、事务、回执、核验、事件和快照。
[状态契约](../../skills_auditor/schemas/lifecycle-status-v1.schema.json) 允许添加读取字段。架构引用从已安装包中解析：架构 ID 是标识符，而非运行时必须从 GitHub 获取。

单独的随附契约涵盖 [批处理](../../skills_auditor/schemas/lifecycle-batch-v1.schema.json)、
[事件](../../skills_auditor/schemas/lifecycle-incident-v1.schema.json)、
[事件列表](../../skills_auditor/schemas/lifecycle-incident-list-v1.schema.json)、
[调查包](../../skills_auditor/schemas/lifecycle-investigation-v1.schema.json)、
[调用](../../skills_auditor/schemas/lifecycle-invocation-v1.schema.json) 以及
保留的 [计划](../../skills_auditor/schemas/lifecycle-retention-plan-v1.schema.json) 和 [回执](../../skills_auditor/schemas/lifecycle-retention-receipt-v1.schema.json)。

JSON Schema 验证结构；运行时还检查校验和、不可变记录身份、跨记录绑定、预期修订、实际文件系统状态和显式计划批准。校验和和本地参与者/工具标签不是签名或认证身份。小型运行时依赖并不消除这些信任限制。

传统回执核验保持无状态：H1 → H2 → H1 可以使同一传统回执再次有效。托管核验会记忆失效。迁移时，需使用 `plan migrate --legacy-receipt` 提供完整的传统回执；无效的传统回执不能用于认可当前字节。
