# 管理多个工作区和环境

请参阅 [Grok Build 集成](grok-environments.md) 了解显式选择加入以及 Cursor 中的 Grok 模型、Grok Build CLI 和 Grok Bot 共享云计算机之间的区别。

`skills-audit workspace` 管理跨本地项目或现有 SSH 连接的已审核集合。它独立于 Potology。Codex、Cursor CLI、Claude Code 和 Grok Build 使用它们本地的项目技能目录。现有集成和生命周期 v1 命令仍然可用；不会自动采用旧安装。

## 重用范围：三原则

将项目特定的技能保存在其所属项目的版本化源代码中。第二个项目的具体需求是检查并显式调整或交付固定版本的理由；它本身并不构成提取通用技能或添加集中目录的正当理由。每个项目保留自己的标准操作程序（SOP）和授权范围。

只有在至少三个独立且观察到的需求暴露出稳定的公共部分后，才考虑共享抽象。重复调用同一技能不算作独立需求。第三个需求触发设计评审，而非自动晋升：仅提取已证明的公共行为，保持项目差异显式。将示例记录在普通规划证据中；无需重用计数器或遥测服务。

对于 `container-workspace-operations`，Magpie 是现有实现，Potology 是第二个请求用例。通用提取和新的中央目录被推迟。现有的工作区绑定、固定版本交付和已审核安装工作流仍在范围内；它们不要求将技能创作转移到中央服务。

请参阅 [认证工作区目录](workspace-catalog.md) 了解注册、版本发现和固定发布规划。

## 身份和存储

| 身份 | 绑定 |
| --- | --- |
| 环境 | 操作员 ID、显式实例生成和目标本地运行时指纹 |
| 工作区 | 环境、工作区 ID、具体路径和目录设备/索引节点 |
| 代理平台 | `codex`, `cursor`, `claude-code`，或显式选择的 `grok` |
| 安装 | 工作区/平台/技能映射到生命周期安装 ID |
| 发布 | Git 提交或显式标记的本地快照，内容/权限哈希和相对入口点 |

两个环境中的相同路径绝不属于同一安装。指纹用于检测意外的运行时替换；它们不是远程加密证明。替换实例需要使用新的状态目录和生成进行显式注册。旧授权不会传递给替换实例。已注册的本地技能根必须保持其在工作区内注册的规范解析；后续重定向会阻止规划、应用、核验和恢复。支持内部别名，前提是它们解析到设置时注册的物理根。

为每个项目提交一个 [工作区声明](../../config/skills-auditor.workspace.example.json)。其 `sources` 记录包含源类型、固定提交、无凭证仓库 URL、包选择、必需文件、相对技能入口点和支持的平台。 `baseline` 选择源 ID；`overrides` 选择显式替代条目或 `null` 排除某个技能。不同版本应使用不同源 ID。两个定义相同别名的基线会阻塞，除非有覆盖解决。

源 `root`、SSH 别名、解释器路径、Potology 工具/状态路径、环境绑定和工作区路径存储在私有控制器注册表中。源声明优先于对应的源绑定元数据。支持旧的仅绑定配置，但应将可移植源元数据迁入仓库。共享声明或发布来源中不应包含凭证材料。

控制器默认为 `$XDG_STATE_HOME/skills-auditor/workspaces`（否则为 `~/.local/state/skills-auditor/workspaces`）。每个目标都有其专用的状态目录，与工作区和源代码树分离。控制器计划、保留的版本和每个目标的结果保持私有。目标候选项、不可变快照、本地生命周期授权、日志和注册保持目标本地。在该环境内跨安装重复使用相同内容。

## 准备本地绑定

这些显式的设置命令保存私有绑定并准备空的本地目录。它们不会激活技能。示例路径必须替换为现有目录；请使用专用的持久状态位置。

```bash
skills-audit workspace environment add laptop --provider local \
  --generation laptop-v1 --state-dir /private/state/skills-auditor-node
skills-audit workspace source add baseline --root /sources/skills \
  --kind git --commit FULL_40_CHARACTER_COMMIT \
  --include skills --include scripts --include templates \
  --require-file scripts/check.py --require-file templates/report.md \
  --entry review=skills/review
skills-audit workspace register project-a --environment laptop \
  --path /work/project-a --declaration /work/project-a/skills-auditor.workspace.json
skills-audit workspace status
```

对于未提交的快照，使用`--kind local`而非`--commit`。计划将其标记为`uncommitted_snapshot: true`并固定其内容哈希。编辑原始内容不会修改活动快照。Git 源代码直接从固定对象读取；脏的工作树文件、检出钩子和过滤器不会进入其中。Git 对象必须已在本地可用；此命令不会获取或提供连接。Git 子模块必须已物化并显式选择。

选择完整的依赖布局。对于条目`skills/review`，保留整个选定的软件包，本地链接指向其快照内部。因此`../../scripts/check.py`保持其含义。使用`required_files`/`--require-file`声明外部辅助和模板文件；每个文件必须存在于选定的固定软件包中。这是显式的依赖接受，而非对任意代码依赖的自动分析。转义、绝对路径、悬挂和循环链接、格式错误的元数据及插件包会阻止捕获。可执行位是内容契约的一部分。包的解码有效载荷限制为64 MiB，传输请求单独限制；将大型集合拆分为更小的源和工作区计划。

## 审核、应用与核验

```bash
skills-audit workspace plan project-a project-b --plan-out reviewed.json
skills-audit workspace apply reviewed.json --approve-plan-id REVIEWED_PLAN_ID
skills-audit workspace verify project-a project-b
```

已保存的计划包含每个目标的环境/工作区生成、有效选择、项目例外、源哈希、生命周期版本的前后状态、迁移范围以及保留的先前版本。规划阶段可能会暂存候选项并持久化核验证据，但不会授予批准或更改活动链接。任何被阻止的目标都会阻止应用该汇总计划。如果需要单独审核，请明确选择一个独立且健康的子集。

应用阶段会重新核验控制器绑定、声明、源内容、目标目录身份、环境生成、未更改的安装、生命周期前置条件和本地发现冲突。它执行已保存的子计划，而不重新发现选择。每个目标在候选暂存前和激活前都会检查可用空间，预留快照和证据空间。容量估算对共享快照负载按验证内容身份计数一次，同时为每个安装预留文件系统和事务证据空间。容量不足会在该目标安装变更前停止。其他目标可能已完成；不保证跨环境的原子性。

用户级、项目级、父仓库和兼容技能根目录会检查同名条目，包括嵌套包和损坏的影子。指向相同内容的独立指针仍是独立寻址的安装，需要明确的迁移决策。本地优先级不会在不同副本间默默选择。不支持的源/平台组合会阻塞。选中且当前拥有的包内发现的条目，只有当它们都解析到完全相同的不可变目录时，才与其选中的扁平别名相同。独立的用户或项目指针即使解析到相同快照，仍需迁移。此区别同样适用于部分工作区事务的显式恢复。
`status` 包含未管理的本地条目，标记为 `legacy_installations`，明确标记为未核验且需要迁移审核；清单永远不会采用它们。

`verify` 核验管理哈希、授权、有效安装视图、本地根冲突和实际文件可读性。其 `native_discovery` 字段保持 `unverified`，除非请求显式本地检查。Grok Build 支持 `verify --native grok` 用于本地目录和实际技能读取；仅文件系统检查不足以证明运行客户端已重新加载其目录。完全接受需新建目标 CLI 会话：

1. 通过本地目录或斜杠调用发现选中的技能。
2. 客户端实际读取其 `SKILL.md` 和选中的依赖文件。解析入口点的物理路径，优先于解释外部相对包引用：本地客户端可能显示逻辑安装链接。
3. 执行声明的有界只读操作并保留成功输出。

记录客户端版本和环境与结果。光标接受适用于 Cursor CLI，不适用于桌面 GUI。缺失或旧版本客户端保持未接受状态；工作区应用不会自动安装、升级或登录它们。现有钩子、插件信任和授权仍由其本地所有者管理。

## 现有 SSH 和可选 Potology

在目标上安装相同的已审核技能审计包，或配置 `--python-path` 为完整的固定副本。注册时不隐藏任何引导、凭据或 VPN 设置：

```bash
skills-audit workspace environment add buildbox --provider ssh \
  --connection existing-ssh-alias --generation buildbox-v1 \
  --state-dir /home/coder/.local/state/skills-auditor-node \
  --python python3 --python-path /opt/reviewed/skills-auditor
skills-audit workspace register remote-project --environment buildbox \
  --path /workspace/project --declaration /work/declarations/remote.workspace.json
```

一个源也可以属于已注册的执行环境。在上述`buildbox`处注册工作区后，在控制器上绑定其包而不解析其路径：

```bash
skills-audit workspace source add remote-baseline --environment buildbox \
  --root /workspace/skills-package --kind local \
  --include skills --include templates --require-file templates/report.md \
  --entry review=skills/review
```

`--environment` 选择源宿主；`--root` 是该处的绝对路径。已注册的提供者捕获包并检查该环境的运行时生成。计划保留私有宿主绑定和源哈希；在任何目标更改之前再次应用捕获。更改或无法访问的源会阻止应用。没有 `--environment` 的源保留控制器本地行为。可移植发布导出包含选定的字节和来源信息，不包含宿主地址、机器路径或授权，因此在原始源不可用后仍可进行恢复。

SSH 使用本地别名及其宿主本地凭证引用，严格的宿主核验、批处理模式且无代理/端口转发。受限的 JSON 工作器仅接受工作区协议操作，不接受任意 shell 指令。认证提示或缺失依赖会被报告，而非替换为其他身份。

`--provider potology` 还要求 `--potology-tools`、`--potology-state`、`--potology-target` 和 `--pairing`。适配器向现有 `potology-env.py` 请求状态、SSH 路由和已验证的连接向量。目标生成必须匹配；所选配对必须属于指向该目标的宿主可执行直接路由。委托路由要求由其宿主执行，且不会成为隐式 ProxyJump 路由。核心模块不导入 Potology 也不读取其凭证。

## 失败、回滚与替换恢复

```bash
skills-audit workspace recover reviewed.json
skills-audit workspace recover reviewed.json --mode resume \
  --approve-plan-id REVIEWED_PLAN_ID
skills-audit workspace rollback reviewed.json --plan-out inverse.json
skills-audit workspace apply inverse.json --approve-plan-id INVERSE_PLAN_ID
```

控制器和目标在效果之前记录意图。丢失的响应是不确定的，既不是明确失败，也不是自动重试。`recover` 在显式恢复之前检查目标日志和稳定的子事务 ID。已完成的子项会被检查，但不会重复指针变更。缺失目标日志且存在子效果时需要调查。恢复部分操作是一个显式动作；普通的 `apply` 会拒绝它。恢复时会再次检查本地发现冲突，然后待处理的子项才会推进，同时保留已完成的兄弟项和任何外部条目。离线目标保持未知状态，而已完成的目标结果仍被记录。部分补偿可以使用现有的每安装生命周期恢复；整体回滚需要已完成部署的证据。

回滚会生成一个新的逆向计划，选择保留的版本或禁用新的安装。它需要新的批准。回滚不会删除有效负载或恢复旧的授权，且被取代的旧应用不能覆盖当前状态。重新启用版本也发生变化的被排除技能是被故意阻止的：先审核保留版本的重新启用，然后再规划更新。

对于重建恢复，单独保留所选的源字节：

```bash
skills-audit workspace export-release reviewed.json --out portable.release.json
skills-audit workspace plan replacement-project --release portable.release.json \
  --plan-out replacement.json
skills-audit workspace apply replacement.json --approve-plan-id NEW_PLAN_ID
```

请先重新注册替换环境/工作区。导出的发布信封包含固定的软件包文件和来源信息，不包含机器路径、目标链接或授权。即使原始源路径消失，它们仍然有效。新的目标规划会验证哈希值和依赖关系，并且仅在应用时发出新的本地批准。重复规划在成功激活后应报告零变更。

## 传统迁移和延迟插件

在新条目通过验收之前，保持可读的传统安装。被占用的非托管条目会阻止正常部署。可以提供一个干净的、相同目标的传统集成回执，使用`plan --legacy-receipt ENVIRONMENT=CONTROLLER_RECEIPT_FILE`表示显式生命周期迁移。它仍必须针对实际目标和完整的软件包布局进行核验；它是证据，绝非传输的授权。布局不匹配的旧版本需要单独审核的迁移，而不是复制孤立的`SKILL.md`。

一个原始的传统回执可以覆盖多个选定条目。规划会验证完整的回执；每个迁移子项保留该原始证据，并在自身生效前重新核验其精确的旧指针、源哈希和公共依赖。已完成的兄弟项不会使剩余子项失效。无关或已更改的选定条目仍会阻塞；恢复时使用记录的子事务，而非伪造替代回执。

受跟踪的链接，包括现有的 Magpie 修复，要求仓库迁移提交/合并请求，明确受影响路径并记录本地接受，方可使旧条目退役。工作区应用不会提交、更改无关根目录或删除外部影子条目。请保留之前的交付及其回滚证据，直到该迁移被审核。容量或连接阻塞不授权清理无关容器数据。

插件转换、跨环境安装/激活、本地登录/钩子信任、上下文同步和遥测聚合不包含在内。未来设计在[问题 #23](https://github.com/ERerGB/skills-auditor/issues/23)中跟踪。
技能追踪访问证据、重用计数和结果评估保持独立；此功能不集中收集任何这些数据。

### Cursor 项目发现

在 Cursor 工作区安装技能时，系统会将已核验的只读软件包快照保存在
`.cursor/skills/.skills-auditor-local/snapshots/` 下。选定的技能名称会链接到该目录中的入口，
以保留软件包内的相对资源路径，并让 Cursor 能列出该技能。已有安装会在下一次审核并应用
安装计划时采用此布局，即使软件包内容没有变化。

如果项目在 Cursor 中使用与 Codex 共享的 `.agents/skills` 目录，请在工作区声明中设置
`"cursor_shared_discovery": true`，然后按常规流程规划和应用。禁用技能会移除可见链接，
本地忽略的缓存仍保留软件包版本以供重用。版本历史和批准仍由环境的注册表管理。核验时，
系统会检查保留的原始软件包和当前启用的项目副本。
