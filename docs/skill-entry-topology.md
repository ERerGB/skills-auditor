# 一个 Skill 入口如何展开

产品设计评审稿。用「报销审核」说明如何从一个入口生成有向子图。图上的引用表示流程允许走到哪里。一次任务实际走过哪几步，需要另看运行记录。

## 先画原生入口

```mermaid
flowchart TD
    D["Skill 根目录"] -->|包含| F["SKILL.md"]
    F -->|文件头| M["必填 name、description"]
    F -->|正文| T["Markdown 使用说明"]
    T -->|按相对路径引用| H["说明文件"]
    T -->|写明脚本路径| S["脚本文件"]
    T -->|按相对路径引用| A["模板等资源文件"]
```

后三条线表示作者可以写出的引用。一份 Skill 可以只有入口文件。资源文件是否存在需要核对目标路径，任务是否读过它需要运行证据。规范推荐用 `references/`、`scripts/`、`assets/` 组织这些文件。[Agent Skills 基础规范](https://agentskills.io/specification#file-references)

四个宿主对同一条模板引用的处理，以及哪些声明能从各自的入口中读出，见[单入口资源协议对照](skill-resource-protocols.md)。

## 围绕 Discover 的连接

实线表示当前仓库原文可核对。虚线表示还需要其他证据：标「可选」的节点要看宿主配置，标「待观察」的节点要看对应任务的记录。每条线只表达箭头上的那个动作。

```mermaid
flowchart LR
    Root["根入口 SKILL.md"] -->|引用| D(["Discover"])
    D -->|引用| Root
    D -->|引用| Cmd["正文指定的 audit 等命令"]
    D -. 引用 .-> Decl["可选通用字段：获准工具、环境要求"]
    Plugin["可选：分发插件"] -. 提供 .-> D
    API["可选：API 任务容器"] -. 提供 .-> D
    Agent["可选：预载说明的子代理"] -. 加载 .-> D
    D -. 调用 .-> Fork["可选：受委派的子代理"]
    Actor["待观察：发起任务的用户或助手"] -. 调用 .-> D
    Run["待观察：根流程中的某次执行"] -. 调用 .-> D
```

| 关系 | Discover 的核对结果 |
| --- | --- |
| 引用文件、命令或声明 | 根入口链接到 Discover；Discover 链回根入口以查阅授权规则，并写出 `skills-audit audit` 等命令。通用格式另允许通过 `allowed-tools`（实验性）声明获准工具，通过 `compatibility` 说明环境要求。Discover 的文件头只有 `name` 和 `description`。命令文本可直接读取，工具授权及命令执行结果要分别核对。[Discover 原文](../skills/discover/SKILL.md) · [Agent Skills 字段定义](https://agentskills.io/specification#frontmatter) |
| 插件或任务容器提供入口 | Claude Code 插件可以分发 Skill，Claude API 可以通过 `container.skills` 为一次请求提供多份 Skill。仓库中 Codex 的 Skill Trace 插件清单指向自己的 `./skills/`，其中只有 `skill-trace`；其提供关系不延伸到 Discover。某个 API 请求是否提供 Discover 要查该请求配置。[本仓库插件清单](../plugins/skill-trace/.codex-plugin/plugin.json) · [Claude Code 插件清单](https://code.claude.com/docs/en/plugins/manifest-reference) · [Claude API 多 Skill 用法](https://platform.claude.com/docs/en/build-with-claude/skills-guide#using-multiple-skills) |
| 子代理加载入口；入口调用子代理 | Claude Code 子代理的 `skills` 字段可指定启动时加载的 Skill。反方向由 Skill 的 `context: fork` 请求宿主将它交给子代理执行，`agent` 可指定执行者。本仓库未找到预载 Discover 的子代理配置；Discover 也没有委派字段。[子代理预载](https://code.claude.com/docs/en/sub-agents#preload-skills-into-subagents) · [Skill 委派执行](https://code.claude.com/docs/en/skills#run-skills-in-a-subagent) |
| 用户、助手或根流程调用入口 | Claude Code 支持用户直接点名、助手通过 Skill 工具发起调用。若要归因于根流程，记录还需关联同一任务中的发起方和 Discover 入口。单次文件读取最多证明访问；单次 CLI 审计也可能由用户直接发起。本次文档核对未运行 Discover。[Claude Code 调用控制](https://code.claude.com/docs/en/skills#control-who-invokes-a-skill) |

## 用本仓库的根入口对照

| 在源文件中看到什么 | 能据此画出的关系 |
| --- | --- |
| 根入口第 22 行链接到 `docs/integration-contract.md` | 入口引用一份具体说明文件。 |
| 第 72 行的 Discover 链接指向 `skills/discover/SKILL.md`，同一行给出 audit 命令 | 入口引用另一份 Skill 说明；表格还给出这个环节建议使用的命令。 |
| 第 79 行用文字排列完整维护流程，Discover 的文件头也把它描述为根入口的子 Skill | 作者明确表达了 Discover 在流程里的角色。其适用条件和顺序可以追溯到原文。 |
| 根入口第 85 行写出 `python3 scripts/skills_audit.py` | 给出了特定条件下可运行的脚本路径。 |

上面的行号对应此稿核对的仓库版本 `fcc6e2f`。[根入口](../SKILL.md) · [Discover 入口](../skills/discover/SKILL.md)

要给「根入口调用 Discover」画一条可按版本解析的边，产品需把源文件中的调用位置、适用条件和目标 Skill 身份对应起来，再记录选定的版本。源文件可以为这种解释提供依据。至于某次任务究竟走到哪一步、通过哪个入口触发，要单独核对那次任务的运行证据。子入口末尾还链接回根入口以查阅授权说明；双向文件链接本身不足以判定流程会递归执行。

## 产品模型中的一次具体展开

下图取同一个成员、团队、项目和环境。「发票识别」可以在初审时调用，也可以在复核时再次调用。

```mermaid
flowchart TD
    E(["入口 · 报销审核"]) -->|在本项目选用| A["报销审核 · 发布版 v3"]
    A -->|包含| S1["步骤 1 · 初审发票"]
    A -->|包含| S2["步骤 2 · 复核金额"]
    S1 -->|识别票面| B["发票识别 · v2"]
    S2 -->|票面有疑问时重新识别| B
    S2 -->|读取| R[/"随包资源 · 金额核对表"/]
```

读图时按步骤在版本中的顺序理解 SOP。两条指向「发票识别」的线代表两个调用位置。若只替换复核时的识别方法，初审仍然走原来的线。子 Skill 自身也可以有步骤和引用，按同一规则继续展开。

## 官方格式和图上箭头的含义

Agent Skills 基础规范把一份 Skill 定义为含 `SKILL.md` 的目录。文件头必填 `name` 和 `description`，正文用 Markdown 写做法。正文可用相对于 Skill 根目录的路径指向脚本、说明和模板，按需加载。例如步骤中写「按 `assets/金额核对表.xlsx` 核对金额」，就能定位图中的随包资源。[Agent Skills 文件引用规范](https://agentskills.io/specification#file-references)

多个独立 Skill 可以在同一任务中配合使用。Claude API 的做法是在请求的 `container.skills` 中列出可用 Skill 及可选版本，由 Claude 按任务需要选用。基础规范没有定义「第 2 步调用某个子 Skill 的指定版本」的通用声明。图中指向「发票识别 v2」的箭头表示我们产品模型中已确认的调用关系。仅凭同一容器里同时安装两份 Skill，不能建立这条边。[基础规范](https://agentskills.io/specification) · [Claude API 多 Skill 用法](https://platform.claude.com/docs/en/build-with-claude/skills-guide#using-multiple-skills)

## 我们的产品对象

下表六个对象及其职责均由本产品定义。稳定 UUID、版本归属、步骤 ID、调用位置和项目资源绑定都是管理能力。普通 Skill 作者只需遵循官方文件格式。

| 对象 | 标识与职责 |
| --- | --- |
| `SkillEntry` 入口 | 指向一个逻辑 Skill。插件或宿主可以提供入口。同一个 Skill 可以有多个入口。 |
| `Skill` 做法 | UUID 标识同一套做法，名称用来展示。 |
| `SkillRevision` 内容版本 | 归属一个 Skill，包含有序步骤和源文件。发布版不可变；一次参与解析的项目稿记录内容摘要及其基础版本。 |
| `Step` 步骤 | 在所属版本里有步骤标识、展示顺序和源文件位置。移动步骤时保留标识。 |
| `Reference` 引用 | 每个调用位置单独记录，属于某版本的某一步。保存源文件位置、用途、目标及已声明的版本要求。一步可以有多条引用。 |
| `ResourceRef` 资源指向 | 随包文件用所属版本和相对路径定位。项目资料用资源绑定定位，在当前上下文检查访问权。 |

`Reference` 的目标可以是 Skill UUID 或资源指向。没有可靠身份时保留源文件及原始引用，标为待确认。同名做法、目录嵌套或一次文件访问都不足以建立一条确定的调用边。

## 生成视图

程序入口为 `resolve(entry, context) → EntryGraph`。上下文包含当前成员、团队、项目、环境及所选项目稿。先解析入口对应的内容版本，再按该版本的步骤逐条解析引用。每条结果保留调用位置和解析情况，例如已找到、版本缺失、目标待确认或无权访问。向用户展示时遵循当前身份的可见范围。

一次展开中，两个引用解析到同一 Skill 的同一内容版本时复用节点，两条边分别保留。遇到当前展开路径上已有的节点时记录回边并停止沿它递归。整个结果可以重建。宿主实际列出的入口和任务实际访问的资源各自带观测时间，分别查询。

## 评审用例

| 操作 | 预期结果 |
| --- | --- |
| 项目 A 只把步骤 2 的识别换成「人工识别」 | 项目稿保留「源自报销审核 v3」。只有项目稿里步骤 2 的那条引用改变。步骤 1、步骤 2 的模板和项目 B 使用的发布版保持原样。 |
| 发票识别回调报销审核 | 展开到先前的审核版本时画出回边，图能有限结束。运行时是否允许回调由执行策略决定。 |
| 同一个入口换到另一成员或环境 | 重新解析可用版本和资源绑定。项目稿的共享范围、环境选择和资源权限分别生效。上一次成功读取私有资料不能代替本次授权。 |
| 引用目标缺失，或任务未开启观测 | 前者保留待处理的引用；后者将实际访问记为未知。两种情况可以分别排查。 |

## 可执行的关系报告

从仓库根目录运行下列命令，即可复查根入口和 Discover。第三条以已有安装收据中的版本 ID 查询该项目保留的快照。

```sh
skills-audit protocol SKILL.md
skills-audit protocol skills/discover/SKILL.md
skills-audit lifecycle --project-root "$PROJECT" protocol "$VERSION_ID" --format json
```

每份报告记录输入文件名、原始字节的 SHA-256，以及关系的动词、目标和出处。Markdown 链接和图片记录所在段落的行范围；一行代码片段中明确写出的包内脚本、资源或说明路径记为路径提及。编号列表、正文提及的 Skill 名称和命令示例保留作者原意，由人复核。首次扫描和重扫都从所给文件计算视图，不会读取引用的目标或执行其中的命令。

| 命令输入类型（`--kind`） | 读取的证据 | 生成的关系 |
| --- | --- | --- |
| `skill`（默认） | 通用文件头、正文 | 文件引用、路径提及、工具声明、环境要求。工具表达式保留原样。 |
| `claude-skill` | 同上，加上 Claude Code 的 `context: fork` 和可选 `agent` | 另记委派给哪个执行者。 |
| `claude-agent` | 子代理文件头的 `skills` | 启动时预载的 Skill 名称。 |
| `claude-plugin` | 插件清单默认搜索目录和显式 `skills` 路径 | 提供 Skill 的搜索位置。要证明具体安装内容，仍需核对该插件版本的目录。 |
| `claude-request` | 请求 JSON 的 `container.skills` | 本次提供哪些 Skill，及所请求的版本。仅传入容器 ID 时，成员从该文件无法得知。 |
| `claude-hook` | `PreToolUse` 事件的 `session_id`、`tool_name: Skill` 和 `tool_input.skill` | 在该会话中尝试点名调用。调用是否完成、由哪个父 Skill 发起仍待其他证据。 |

宿主输入用于离线核对一份显式选定的文件。工具请求和挂钩报告只输出关系字段，原始提示、工具参数正文不会写入关系表。文件名、会话标识、URL 和源文件摘要仍可能含有私有信息。[Claude Code 挂钩事件](https://code.claude.com/docs/en/hooks#pretooluse)

| 生命周期时点 | 可以核对什么 | 核对入口 |
| --- | --- | --- |
| 编辑候选文件 | 这一份文件声明的关系，按原始内容摘要区分修改前后 | `protocol FILE` |
| 安装或更新已应用 | 指定 Skill 的受管版本和入口，以及该快照声明的关系 | 收据中的 `version_id` → `lifecycle protocol` |
| 回退到旧版 | 本次回退收据选中的旧版本及原有关系 | 同一个旧版本 ID 重新生成报告 |
| 停用、撤销授权或快照已清理 | 仍保留的版本可以做历史检查。当前能否使用要查安装状态；内容已清理则无法重建关系 | `lifecycle status`、`lifecycle protocol` |
| 任务运行时 | 某会话提出调用请求，另有文件访问证据时可分别核对 | `protocol --kind claude-hook` 和 Skill Trace |

安装、更新和回退沿用[受管生命周期](managed-lifecycle.md)。查询版本时持有项目注册表锁，核对快照内容与记录的摘要，再读取当时选用的入口，包括嵌套目录。报告附带既有版本和 Skill 标识。旧记录缺少入口字段时从快照根目录读取；快照损坏或已清理时返回错误。项目最新工作文件、某次获准使用的选择、一次运行的访问证据分别有各自的来源。[调用选择与观测](skill-contract.md#managed-versions-and-recovery) · [Skill Trace](skill-trace.md) · [JSON Schema](../skills_auditor/schemas/protocol-relations-v1.schema.json)

前文的跨账号视图、项目改稿时替换单条调用边和任务锁定版本属于产品设计，当前报告只实现本节列出的关系。
