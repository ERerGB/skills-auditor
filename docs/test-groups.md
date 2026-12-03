# 维护者如何单独验收一个测试组

从仓库根目录选一条命令运行。每次自动分配新的运行编号，启动时打印 JSON 收据路径，随后逐步写入观察值。默认目录为 `.skills-auditor-local/test-groups/`。在运行目录的 `receipt.json` 中按顺序查看 `scenario`、`step`、`expected`、`observed` 与 `status`。

| 组 | 固定输入 | 本次改变什么 |
| --- | --- | --- |
| single-entry | 一个临时项目、候选 wheel、员工报销审核合成包 | 移除必需模板或发票子 Skill，删除新版模板，恢复旧版时移除当前项目的制度文件 |
| cross-ai | 同一测试账号与订阅、同一 wheel、同一报销包、两份干净项目副本 | 分别通过 Codex 和 Claude Code 的原生目录发现入口，读取模板字段 |
| cross-environment | 同一 staging 账号、登记版本、Codex 与 wheel | 在 A 勾选、应用、取消勾选和维护项目稿，每步同时检查 B 和相应兄弟项目 |

需要比较真实 CLI 对同一请求的多种执行路径和通过率时，使用[批量旅程 Benchmark](../experiments/skill-trace-journey/batch-guide.md)和[对应 Skill](../skills/skill-trace-benchmark/SKILL.md)。

## 输入与命令

单入口组选择同时含 PR #48 依赖预检和四种资源适配器的候选 wheel。准备好该 wheel 的 Python 运行依赖。单入口发布门禁还使用私库 `codex/release-dependency-index` 的 SQLite schema 和发布函数；云端两组使用基于该分支的 #49 私有执行器。将 `WHEEL` 和 `REGISTRY` 指向选定的 wheel 文件和对应私库检出目录。合成的[报销入口](../scripts/test_groups/fixture/expense-review/SKILL.md)及其同级子 Skill 随本仓库提供。

```sh
python3 scripts/run_test_group.py single-entry --wheel "$WHEEL" --registry "$REGISTRY"
python3 scripts/run_test_group.py cross-ai --wheel "$WHEEL" --registry "$REGISTRY"
python3 scripts/run_test_group.py cross-environment --wheel "$WHEEL" --registry "$REGISTRY"
```

跨 AI 组默认运行 Codex 和 Claude Code。以下两条命令分别启动新的 Cloudflare staging 容器，从同一发布摘要安装订阅项到项目的 `.agents/skills`。DSH 用原生 `skill` 工具加载报销指引，再用 `read` 读取模板。Cursor CLI 通过 ACP 查询项目目录和可用模型。如需补查，使用同一账号的 `--list-models`，再显式选择 Grok。收据分别记录请求的型号、会话实际型号、Read 工具结果及 CLI 结束事件。缺少专用凭据或账号没有可选 Grok 时，收据标记对应步骤为 `unverified`。

```sh
python3 scripts/run_test_group.py cross-ai --client dsh --wheel "$WHEEL" --registry "$REGISTRY"
python3 scripts/run_test_group.py cross-ai --client cursor-grok --wheel "$WHEEL" --registry "$REGISTRY"
```

单入口组离线运行，在临时目录中创建项目、候选版本和 SQLite 数据库。用同一组命令可独立重跑。云端控制器使用 Python 3.12。执行器的位置、staging 配置、原始日志和清理命令见私库的 `staging/groups/README.md`。跨环境首先复现既有测试账号的发布项与双容器状态表，收据中的摘要取自该发布项。CI 的 Ubuntu/macOS 安装包回归另见[安装包 E2E](ci.md#installed-cli-e2e-gate)。

单入口组还会用四个宿主的资源规则检查恢复后的报销模板，再在临时副本中模拟缺少模板、限定适用文件、声明工具和关闭调用。DSH 的 URL 和提供方自管资源也各检查一次。29 项期望值与实测值见[单入口资源协议收据](test-group-host-resources.example.json)。[四家官方规则对照](skill-resource-protocols.md)

## 如何读失败

- `passed` 表示这一步实际取得预期观察值。单入口先读回候选节点与边，再按模板反查历史版，最后用当前项目资源重新计划恢复。检查具体失败的发布、安装或恢复步骤。
- `failed` 表示执行错误或实测值不符。跨 AI 分别看客户端版本、目录发现、工具读回字段。跨环境按场景、阶段和 A/B 查账号列表、订阅、原生入口及兄弟项目。最后检查容器与临时身份清理。
- `unverified` 表示缺少运行条件，例如 wheel、依赖分支、staging 服务、CLI 或模型凭据。按收据提示补齐后重新运行。退出码分别为通过 0、失败 1、未验证 2、待实现 3。
- `pending` 表示规则待实现。跨用户与团队预留同团队成员与发布者的可见和使用范围、项目稿编辑权、团队版发布权，以及跨团队的查看、使用、编辑和发布拒绝场景。运行 `python3 scripts/run_test_group.py users-teams` 可生成预留清单。角色和权限语义确定后增加组合用例。

公开分享时只使用收据中的合成值与脱敏事实。原始模型事件、资源地址、环境身份、凭据与请求正文保存在私有侧。

## 一次实测收据

[单入口实测收据](test-group-receipt.example.json)使用合成报销包、PR #48 候选 wheel 和本地临时数据库，15 项检查通过。查找 `reverse-template-lookup` 可看到引用模板的旧发布摘要和合成 Skill 身份。查找 `restore-without-current-policy` 可看到恢复计划被阻止的具体步骤。用相同输入重跑时，比较 wheel、Skill 和两个发布版本的摘要；每次运行编号独立生成。

本机 Codex 0.170.0 和 Claude Code 2.1.332 分别从干净项目中发现报销入口，并通过工具读回同一个合成模板字段 `review_field=EXPENSE-QA-7341`。两次使用同一 wheel 与 Skill 摘要，项目使用本地合成副本。目录发现、工具读回与进程结果见[跨 AI 本机补测收据](test-group-cross-ai-local.example.json)。

### 2026-11-30 staging 实测

| 范围 | 实际观察 |
| --- | --- |
| 跨环境 | Cloudflare Containers 分别运行兄弟项目、订阅和项目来源三个场景。双容器历史检查器重新核对 34 行全部通过。三次清理各销毁 2 个容器，6 个旧凭据全部返回 401，每次临时数据库行数均为 0。 |
| 跨 AI | 两个干净项目安装同一候选 wheel 和发布包，订阅相同的两项 Skill。Codex 0.170.0 和 Claude Code 2.1.332 均从原生目录发现报销入口，分别通过只读 shell 和 Read 工具读到 `review_field=EXPENSE-QA-7341`。13 项通过。临时凭据已撤权，容器已销毁，临时数据库行数为 0。[云端脱敏收据](test-group-cross-ai-staging.example.json) |
| 中断与回收 | 绑定测试身份后注入中断。收据记录 `after-bind: interrupted`，旧凭据请求返回 401，临时数据库行数为 0，1 个容器已销毁。用相同编号重复回收，临时行数仍为 0，容器仍已关闭。 |

Cursor CLI `2026.11.22-e9042b2` 与 DSH `0.2.2-rc.5` 已分别在干净的 staging 容器启动。两个收据各通过 7 项，包括相同的 wheel、发布包、两项订阅及清理。首次执行时两项专用模型凭据均未绑定。

配置专用凭据后，Cursor CLI 在真实项目中请求 `grok-4.7-low`，会话回报 `Grok 4.7 256K Low`，Read 工具读回 `review_field=EXPENSE-QA-7341`，进程正常结束。11 项检查中 10 项通过。未通过的是原生目录发现：安装的 Skill 是指向目录外的符号链接，ACP 没有列出它。在另一干净项目将同一份 Skill 作为普通目录放入同一位置，ACP 成功列出。收据的 `directory` 始终取自候选 wheel 的真实安装。

DSH `0.2.2-rc.5` 在独立容器通过 10/10。原生 `skill` 工具加载了候选客户端实际安装的报销入口，`read` 工具读回合成模板字段，进程正常结束。DSH 与 Cursor 两次最终验收各撤销 1 个临时身份、销毁 1 个容器，清理后的临时数据库行数均为 0。


### Cursor 原生发现修复后复测

使用客户端提交 `4f3905f` 的候选 wheel 和服务端测试执行器提交 `f0626b2`。共享目录的项目声明设置 `cursor_shared_discovery` 为 true。沿用同一报销发布包和两项订阅，Cursor 原生目录列出报销入口，Grok 4.7 256K Low 通过 Read 工具读回模板字段。11 项通过，临时数据库行数归零，测试凭据已撤销，容器已销毁。[脱敏验收收据](test-group-cursor-staging.example.json)
