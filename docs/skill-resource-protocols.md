# 同一份报销 Skill，四个客户端怎样找资源

「员工报销审核」的入口链接到 `assets/expense.txt`，正文还要求调用 `invoice-check`。前者提供了能在本地检查的文件路径。后者只给了一个名字。我们把「核对发票」绑定到已登记 Skill 的 UUID，并规定它是否必需，依据是随版本保存的依赖清单。一次任务是否实际调用了它，要查该次运行的工具记录。[报销入口](../scripts/test_groups/fixture/expense-review/SKILL.md) · [依赖清单](../scripts/test_groups/fixture/expense-review/skills-auditor.dependencies.json)

## 官方提供了什么

| 客户端 | 从哪里发现入口 | 对这份报销流程有什么影响 |
| --- | --- | --- |
| OpenAI Codex | 项目和用户的 `.agents/skills` 等目录。Skill 可以随包提供模板、资料和脚本。 | `agents/openai.yaml` 可另外指向随包图标、声明依赖的 MCP 工具。关闭 `allow_implicit_invocation` 后，用户仍可点名使用。检查器分别记录图标文件的存在状态和工具声明。[Codex 官方文档](https://developers.openai.com/codex/skills) |
| Cursor | 项目可使用 `.cursor/skills` 或 `.agents/skills`。仓库内嵌套的入口可随所在目录生效。 | 正文按 Skill 根目录引用模板或脚本。`paths` 指定处理哪些项目文件时展示这个 Skill，可写列表或逗号分隔字符串；旧字段 `globs` 可回退使用。`disable-model-invocation` 支持仅手动调用。在 Cursor 中选择 Grok 模型也沿用 Cursor 的入口规则。[Cursor 官方文档](https://cursor.com/docs/skills) |
| DeepSeek Harness（DSH） | 本地提供方从项目的 `.dsh/skills`、`.agents/skills` 等位置选取入口。目录包以包目录为基准，单个 Markdown 入口以所在目录为基准。 | 提供方也可以交回带 `resourceBase` 的定义。它可以是目录、URL，或由提供方自行解释的位置，也可以省略。模型自动使用和用户点名使用可以独立配置。检查器保留所声明的位置，只有直接传入本地入口时才检查本地文件。[DSH 协议](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/docs/subsystems/skills.md) · [本地提供方实现](https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/skill/skill-filesystem/src/index.ts) |
| xAI Grok Build | 从当前目录向仓库根查找 `.grok/skills`，也支持用户目录、启用的插件和配置中的其他目录。 | `paths` 用 Gitignore 模式限制展示时机。`user-invocable: false` 会同时对用户和模型隐藏；该字段只有字面值 `true` 表示启用。`allowed-tools` 可声明工具提示，工具授权由运行环境决定。[xAI 官方文档](https://docs.x.ai/build/features/skills-plugins-marketplaces) |

## 怎么检查一个入口

在仓库根目录运行下面的命令。把最后一个参数换成 `codex`、`cursor`、`dsh` 或 `grok-build` 即可核对相同文件在不同宿主下的声明。

```sh
skills-audit protocol scripts/test_groups/fixture/expense-review/SKILL.md --resources cursor
skills-audit lifecycle --project-root "$PROJECT" protocol "$VERSION_ID" --resources codex
skills-audit protocol definition.json --resources dsh-definition
```

第一条检查当前目录里的模板。第二条检查所选版本的已校验快照，可在项目更新或回退后重查旧版。第三条读取 DSH 提供方返回的定义的 JSON 副本，保留资源基准和相对引用，避免把远端引用误认成本机同名文件。

| 报告字段 | 如何解读 |
| --- | --- |
| `resources` | 每条引用有来源文件、所在行段或元数据字段。Markdown 链接和图片记录为 `references`，行内代码中明确写出的标准目录路径记录为 `mentions-path`，Codex 图标单列为 `ui-asset`。 |
| `status` | `file`、`directory`、`missing` 来自本地路径检查；`outside-entry` 表示超出入口目录；`unverified` 表示无法确认，例如特殊文件。`document` 是本文内引用，`external` 是外部地址，`declared` 是只有提供方声明的位置。 |
| `tools`、`file_scope`、`invocation` | 分别记录声明的外部工具、入口中写出的适用文件模式，以及用户和模型的调用设置。原生发现、实际权限及成功读取由跨 AI 组检验。 |
| `source`、`metadata_source` | 记录输入文件及其 SHA-256。检查保留版本时也记录 Skill 和版本身份。资源行的位置相对于所选入口目录。 |

检查器读取显式输入及 Codex 可选元数据，只查询本地引用目标的文件类型。外部 URL、MCP 服务、脚本和自然语言中的调用均不触发执行。普通链接缺失会反映在报告中；要阻止发布，需要在依赖清单中将该项标记为必需。[报告结构](../skills_auditor/schemas/protocol-skill-resources-v1.schema.json) · [单入口验收方法](test-groups.md)
