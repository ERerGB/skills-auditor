# 经过身份验证的工作区目录

**0.13.0 及后续版本**支持客户端登记、发现、校验、按摘要解析和生成计划。发布者可以推广已封存的版本，或回到仍保留的摘要。

一个注册的 Worker 通过其私有的 D1 绑定为已注册读者提供服务。操作员通过 D1 控制发布。每个客户端生成一个独特的 256 位读者凭证。D1 存储其 SHA-256、客户端标签和工作区。移除读者行即吊销该凭证。使用 TLS 并保持本地配置文件仅限所有者访问。每个 Worker 响应请求私有且不存储缓存。禁用此服务的公共资源、预览 URL 和调用日志。

## 发布的 v0.13.0 客户端

安装已审核的发行版，并在目标客户端运行以下命令。提供从您的工作区操作员处获得的 HTTPS 源和工作区标识符。

```sh
skills-audit workspace catalog enroll --origin "$REGISTRY_ORIGIN" --workspace "$WORKSPACE"
skills-audit workspace catalog discover
skills-audit workspace catalog resolve --out private-catalog.json
skills-audit workspace catalog resolve --pin "$SHA256"
skills-audit workspace catalog plan project-a --pin "$SHA256" --plan-out reviewed.json
```

注册后，通过现有的已认证操作员通道，将打印的凭证 **摘要** 绑定到目标宿主和工作区。发现功能需要此服务器端绑定。默认凭证文件位于客户端的私有配置目录下。使用 `catalog --profile FILE` 选择其他身份。客户端在每次解析时检查其已注册的工作区，获取固定内容地址，核验完整的压缩负载，物化并核验包哈希、必需文件和技能元数据，返回代码风格检查回执和每个名称的处置结果。升级后旧的摘要仍可检索。私有目录导出包含已审核的源字节。

使用[工作区管理](workspace-management.md)注册目标项目并选择其基线中发布的源 ID。目录规划保留显式排除项并捕获本地绑定的项目覆盖。它拒绝冲突的声明基线来源。应用和本地核验遵循现有的已审核计划工作流。注册表可用性和本地客户端发现是独立的观察。

## 发布不可变的 v1 版本

使用隔离的 Worker 和专用的 D1 数据库。将[示例配置](../../services/workspace-registry/wrangler.example.jsonc)复制到私有操作员状态，设置已验证的账户和数据库 ID，并使用提供的[Worker](../../services/workspace-registry/worker.mjs)。对空数据库应用一次[架构](../../services/workspace-registry/schema.sql)。通过将客户端摘要、工作区和唯一标签插入 `readers` 来绑定已验证的注册。切勿上传客户端配置文件。

目录对每个已审核名称只有一个处置。只有 `available` 条目可以指向源。仅上游项目保持在其官方更新通道。操作员在组装可移植版本之前，会审核所有权、再分发范围、包选择、项目覆盖和依赖合同。Lint 证明通过 SHA-256 绑定私有审核。将原始证据保存在注册表之外。使用已安装 CLI 的 `workspace catalog lint FILE` 来验证目录。

[操作员工具](../../services/workspace-registry/prepare.py)生成针对固定数据库的私有 SQL。请在已审核的 CLI 环境中运行。每次远程操作都使用选定的 Wrangler 配置文件和显式配置。

```sh
python prepare.py --out stage.sql stage private-catalog.json
wrangler d1 execute "$DB" --config "$CONFIG" --remote --file stage.sql
python prepare.py --out promote.sql promote "$WORKSPACE" "$SHA256" "$CURRENT_GENERATION"
wrangler d1 execute "$DB" --config "$CONFIG" --remote --file promote.sql
```

初始代数为零。暂存区验证发布，计算其确定性压缩字节的哈希值，插入数据块并封存其数量和总大小。Worker 仅提供带有推广记录的内容。推广插入在其预期代数为当前时，原子性地推进指针。通过在新代数推广保留的摘要来回滚。在不确定写入后，检查命名发布和指针历史记录，然后重试。发布私有材料前，核验匿名、无效令牌和跨工作区拒绝。

每个名称的 `findings` 代码保留观察到的本地冲突和源限制。已审核的规范包可以与观察到的本地覆盖共存。其源树摘要涵盖文件内容、路径和权限。便携包还包括声明的必需文件。目录审核可以重复进行，无需执行技能代码。

## 账户目录和环境订阅（0.14.0）

> **需要 0.14.0 客户端，并需要支持账户目录的服务。** 下面的注册、订阅、选择和观察命令不在 0.13.0 安装包中。

[项目插件设计](https://github.com/ERerGB/skills-auditor/blob/b7362919e7dd71321604d444294265388d3f40d4/docs/project-plugin-design.md) 描述了管理可重用过程的拟议用户体验及其与运行任务的交互。

生产版 v0.13.0 服务支持不可变发布。0.14.0 客户端还支持目录启用的宿主。每个工作区即为一个账户目录。所有已注册环境均可浏览其注册信息。新环境初始时无任何订阅。账户目录在账户发布首个版本前也可工作。

| 记录 | 身份和范围 | 含义 |
| --- | --- | --- |
| 技能 | 可移植 UUID | 跨版本标识逻辑技能。所有者可离线使用 `catalog new-id` 生成，并放置于项目的 `skill_ids` 映射中。新本地管理条目在未声明 UUID 时分配项目本地 UUID。 |
| 账户注册 | 工作区和技能 UUID | 账户所有者显式将技能添加至列表。注册可先于发布。账户显示名称可独立于 UUID 变更。 |
| 发布条目 | 工作区、发布摘要和技能 UUID | 标识该修订的本地名称。对于已核验的 Git 包，条目记录仓库、提交和相对 `SKILL.md` 路径。未知来源返回 null。 |
| 订阅 | 已注册环境 UUID 和账户技能 UUID | 记录该环境的选择加入。凭证轮换可将替换凭证绑定至相同环境 UUID。替换环境获得新的 UUID。 |
| 本地观察 | 环境、项目、平台、发布摘要、技能 UUID 和扫描时间 | 记录客户端在该项目中的观察。成功的 Codex 扫描可显示启用名称一次、多次或缺失。未扫描条目为未核验。 |

账户注册是所有者的显式操作。离线生成 UUID，保存在源项目声明中，然后使用所有者配置文件注册其显示名称和可选的仓库相对 `SKILL.md` 路径。此操作仅发送元数据。发布者独立将相同 UUID 链接至不可变发布中的已核验条目。目录响应区分所有者声明路径与固定的仓库、修订和条目文件。注销操作会废止列表并清除其环境订阅。历史包曾经分发的内容保持原样。

```sh
skills-audit workspace catalog new-id
skills-audit workspace catalog --profile "$OWNER_PROFILE" register "$SKILL_UUID" --name review --source-file skills/review/SKILL.md
```

在已注册的目标上运行0.14.0 命令行界面（CLI）。`list` 显示整个账户目录。`select` 显示复选框并接受数字以切换选项。对于脚本，使用 `subscribe UUID` 或 `unsubscribe UUID`。更改订阅会立即记录意图。原生链接通过现有的已审核计划和应用流程进行核对。

```sh
skills-audit workspace catalog list
skills-audit workspace catalog select
skills-audit workspace catalog plan project-a --pin "$SHA256" --plan-out reviewed.json
skills-audit workspace apply reviewed.json --approve-plan-id "$PLAN_ID"
skills-audit workspace catalog observe project-a --pin "$SHA256"
skills-audit workspace catalog list --project project-a --pin "$SHA256"
```

目录宿主将经过身份验证的读取器绑定到其环境中。客户端针对本地注册的项目运行目录规划，因此控制器的选择不能用于不同的 SSH 目标。应用和恢复操作会再次检查读取器绑定和所选注册。显式的项目排除始终优先。选定的父包如果暴露了未选的嵌套条目，则会产生带有该嵌套名称的阻塞计划。

项目拥有的本地源保持显式状态。本地基线或覆盖可以在账户订阅关闭时使用临时目录。完全本地项目可以离线使用普通的工作区命令。其源字节和未注册名称不会出现在目录报告中。对于已注册技能的草稿，在项目的 `skill_ids` 下以其别名记录相同的 UUID。上传的观察包含已注册的 UUID、本地状态和可选的条目文件摘要。它绝不会传输本地路径或主体。匹配的条目字节建立条目级别的证据。整个包的完整性来自发布核验。

取消订阅后，项目的托管安装将被禁用。要使用草稿，需绑定其本地源并声明技能的项目覆盖，然后针对该项目进行规划和应用。更改的草稿会产生一个 `enable-from-source` 操作，该操作保持安装身份并直接发布已审核的草稿。后续编辑需要再次规划和应用。环境的云订阅保持关闭。目标上的独立安装的本地条目仍受现有所有权和冲突检查的约束。

目录将历史观察与订阅变更分开保存。旧扫描在复选框更改后仍保留其时间戳。失败的本地检查会保留最后一次成功的回执。Codex 是此版本中支持的观察报告工具。

## 项目的依赖预检

员工报销流程可以声明发票核验是必需步骤，而常见问题是可选阅读。将 `skills-auditor.dependencies.json` 与入口 `SKILL.md` 放在一起，并纳入发布包或项目自有的技能包。[依赖清单](../../skills_auditor/schemas/workspace-skill-dependencies-v1.schema.json)是需要主动启用的 Skills Auditor 扩展；普通 Markdown 链接仍只是引用。

```json
{
  "schema_version": "skills-auditor-dependencies/v1",
  "dependencies": [
    {"step": "Fill out the expense form", "required": true, "kind": "project-file", "target": "expense-template"},
    {"step": "Verify the invoice", "required": true, "kind": "skill", "target": "62fb264a-e13b-4df8-88b7-49f84bcd3bf3"},
    {"step": "Read the FAQ", "required": false, "kind": "file", "target": "references/faq.md"}
  ]
}
```

- `file` 是从所选技能入口出发、位于技能包内的相对文件；目标客户端会检查该文件能否实际打开。
- `project-file` 是项目所有者在工作区声明中定义的绑定，例如 `"dependency_files": {"expense-template": "forms/reimbursement.xlsx"}`。解析限制在项目内，只接受普通文件的相对路径，不接受软链接、硬链接或跨越嵌套项目边界。
- `skill` 是另一项已选技能的可移植 UUID。本地技能的 ID 在项目的 `skill_ids` 中声明。报告会记录实际解析出的包摘要和入口。每项已选技能的依赖只检查一次，包括多个步骤共用的依赖和依赖环。预检只验证可用性，不保证循环工作流在运行时能终止。

用 `skills-audit workspace catalog select --project PROJECT` 按固定目录和项目覆盖项预览变更，并逐组确认建议新增的**环境**订阅。拒绝任一组会取消本次拟议选择。最终预览后，注册表逐项写入已确认的订阅；网络中断可能只写入一部分，先检查订阅列表再重试。启用技能仍需审核并应用项目计划。

脚本可用 `catalog subscribe UUID --project PROJECT` 无提示报告缺少的必需 UUID。不带项目参数的 `catalog subscribe UUID` 只记录环境同意。尚未发布版本的账户注册项仍可在环境层选择。在项目之外，交互选择会使用唯一一个已注册的本地项目，否则会请你指定。

查看目标工作区计划中的 `dependencies` 行。必需项必须就绪；可选项会报告状态，不阻止安装。应用和恢复会在发布待安装条目之前，在目标环境重新核验生效的入口和资源绑定。此检查覆盖该客户端执行的工作区部署。私有服务地址、宿主沙盒策略和第三方登录须单独检查；清单不会获取远程 URL，也不会执行流程。
