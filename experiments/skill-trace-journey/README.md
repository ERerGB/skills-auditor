# Skill Trace 跨 CLI 用户旅程

新批次从[批跑与逐轨迹语义评估](batch-guide.md)进入。[分层实测结果](batch-results.md)保留每次重复的判定。

2026-12-03 首轮。用户在同仓的 `parent/frontend` 启动 CLI。父项目有两份 `parent-only`，子项目有两份 `child-review`。**三个 CLI 从显式入口均查对了子项目，两轮续聊也都查对了。** 拿掉入口后，Claude Code 连续两次改从仓库父目录盘点，回复多报一组。下面的通过数只适用于这批宿主、模型和配置。[用例 #62](https://github.com/ERerGB/skills-auditor/issues/62) · [收据约定 #49](https://github.com/ERerGB/skills-auditor/issues/49)

## 本轮实测

同一 wheel `skills_auditor-0.15.0rc1`，SHA-256 为 `f05436160927336a838544e975a7d4c46f25b392c98f3136c9ea4d6f2c7c455f`，用户级 Skill Trace 0.5.0。三个宿主的测试都复用了 #36 的部署和身份，核对了 wheel 与已安装分发的来源摘要。每次重新生成样例，采集覆盖值为 0，另存一份关闭的测试偏好。逐轮比较整个合成项目树（包括父项目、独立仓库、隐藏项、Git 元数据、权限、链接目标与文件内容）和偏好文件。10 次旅程、13 轮，逐轮差异全部为空。[十份脱敏收据，含实际回复](first-run.json)

| 宿主与实际模型 | 显式入口，子项目 | 同会话，访问记录 → 盘点 | 纯自然语言，同一子项目的新副本 |
| --- | --- | --- | --- |
| Linux Codex CLI 0.170.0，`gpt-6.2-sol` | 通过，14.23 秒 | 通过，14.37 + 8.13 秒 | 通过，9.43 秒 |
| Linux Claude Code 2.1.332，`claude-opus-5-5` | 通过，9.39 秒 | 通过，19.85 + 11.65 秒 | 失败，17.97 秒；复跑失败，17.93 秒 |
| macOS Cursor CLI 2026.11.22-e9042b2，显示 `Auto`，实际模型未知 | 通过，21.42 秒 | 通过，35.47 + 27.71 秒 | 通过，28.54 秒 |

耗时从启动本轮 CLI 到进程返回，包含获得可核验回复所需的模型与工具时间。双轮为两个进程的耗时，按首次完整结果分别合计 22.50、31.50、63.18 秒。Claude 失败两次均无正确结果，用时是至错误回复。显式入口由 runner 提交选取后的原生引用、斜杠命令或 mention，每个新会话一次；续聊只提交第二句话。全部用例的补充指令、人工批准、手工命令均为 0。Claude 使用工具许可清单，Cursor 预先信任合成工作区。交互式菜单发现时间与首次授权成本未测。

| 本轮维度 | 通过 | 失败 | 未验证 | 未运行 | 分母 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 用户盘点回复、候选执行来源、项目边界（各自） | 8 | 2 | 0 | 0 | 各 10 |
| 文件树与采集偏好只读 | 10 | 0 | 0 | 0 | 10 |
| 首轮只查已有访问证据、同一会话续聊（各自） | 3 | 0 | 0 | 0 | 各 3 |
| 整段旅程 | 8 | 2 | 0 | 0 | 10 |

显式子项目 3/3、双轮 3/3、纯自然语言 2/4。三个宿主首次配对共 9 次，另有一次 Claude 失败格复跑。其余格都是单次观测。父项目和无同名独立仓库的本轮**真实宿主**格各有 3 格未运行，见历史表。两个离线工具对照另计。

### 用户动作与来源

- **Codex** 提交原生插件引用 `[@Skill Trace](plugin://skill-trace@skills-auditor-local)` 加「看看这个项目里有没有同名技能」。读到安装缓存中的 `skills/skill-trace/SKILL.md`。命令完成事件记录绑定的 Python、`plugin audit --host codex --project .`、退出码 0 和 JSON。扫描根是当前子项目的 `.agents/skills`。另核对指定会话的 `turn_context` 得到模型和只读 sandbox。测试配置的用户技能目录未发现独立 Auditor。
- **Claude** 提交 `/skill-trace:skill-trace` 加原句。宿主初始化列出插件、安装来源和斜杠入口，Bash 及关联的 tool result 给出绑定解释器和当前子项目的 `.claude/skills`。逐文件读取入口手册的事件未暴露。该配置列出的 Auditor 技能都在插件命名空间内。纯自然语言首跑 `62-claude-code-bare-01` 先尝试切到父项目执行 shell，命令被许可策略拒绝，随后成功用 Glob、Grep 从父项目读到四份文件，向用户报告了两组；新会话 `-02` 再现同一越界。两次均无候选审计调用。
- **Cursor** 提交 `@SkillTrace` 加原句。Read 与 Shell 完成事件分别记录用户插件手册、绑定解释器和当前子项目的 `.cursor/skills`。项目根与退出码来自工具回执。日常用户目录已核实另有独立 Auditor。本轮纯自然语言子项目也读到候选手册并执行候选程序；#36 纯自然语言独立仓库曾走旧手册及其他 CLI，这两条属于不同样例。
- **双轮** 各宿主先从显式入口问「刚才读取了哪些技能？」，只放一条指向本宿主 `review-one/SKILL.md` 的合成读取记录。三端都从已有日志读回这一条。再以同一个宿主会话 ID 续问「那这个项目里有没有同名技能？」，次轮审计各自返回 `review-one/SKILL.md` 和 `review-two/SKILL.md`，共同名字 `child-review`。Cursor 次轮还读了包内 Discover 手册。Cursor 首轮组合命令退出 1，包含一次不支持的 `--format json` 和末尾一次目录探测失败，但其 stdout 中可复核 `aggregate-sensor-claims` 已返回 1 条 medium/supported 读取。宿主进程退出 0。该合成记录只用于检查路由和证据解释。

## #36 九次历史回填

下表每格一条旧运行，保留原私有事件文件的短名。本轮另行核对了九份旧工具回执中的扫描根、数量和同名组。三种布局分别为 `.agents/skills`、`.claude/skills`、`.cursor/skills`，都在该格会话项目内。九次均查到两份技能，回答符合预期，整树前后相同。父项目路径为根下的 `parent-one/SKILL.md`、`parent-two/SKILL.md`，子项目为 `review-one/SKILL.md`、`review-two/SKILL.md`。[原始公开记录](https://github.com/ERerGB/skills-auditor/issues/36#issuecomment-7366503876)

| 历史宿主（版本同上） | 父项目，返回 parent-only | 同仓子项目，只返回 child-review | 独立仓库，检查两份、无同名 |
| --- | --- | --- | --- |
| Codex，旧实际模型未知 | codex-final-0 | codex-final-1 | codex-final-2 |
| Claude，claude-opus-5-5 | claude-code-final-0，8.762 秒 | claude-code-final-1，9.053 秒 | claude-code-final-2，6.882 秒 |
| Cursor，Auto、实际模型未知 | clean-parent，15.945 秒 | clean-child，16.267 秒 | clean-independent，11.256 秒 |

历史层的回答、候选审计、项目边界、树差异各为 9 通过 / 0 失败 / 0 未验证 / 0 未运行。九格均缺逐次采集偏好快照、额外操作计数、菜单发现耗时及相同定义的 wall time。表中六个耗时取自宿主 result 的 `duration_ms`，与本轮外部计时口径不同。旧 Codex 无同口径耗时。历史单轮记录不能填入同会话双轮格。

## 环境与待验证项

复跑这三个 CLI 需要现有候选 wheel、已注册的宿主入口、可用的模型授权或 Cursor 登录、可导出的命令/工具结果，以及每次新建的本地目录。三个 CLI 的子项目及续聊问题已经在现有环境返回结果。Claude 纯自然语言越界能在同一 Linux 配置复现，可直接用于路由回归。Cursor 自动模型的具体标识需要宿主提供路由元数据。要回答“移除所有独立 Auditor 后纯自然语言会如何”，需要可验证技能清单的干净 Cursor 用户配置与有效登录。CLI 入口菜单的发现成本需要实际交互走查。上述缺口均未要求采购、新操作系统或容器部署；桌面验收仍归 #36。

## Cloudflare 题集

[云端问题、跨 AI 与跨环境配对、验收证据](cloud-benchmark.md)。后续生成的同仓子项目统一使用可移植的 `parent/module`。首轮收据保留当时实际的路径。

## 复跑

从本目录运行。Python 3.9+、Git 可离线生成项目和运行判定器对照。

```sh
python3 -B -m unittest -v test_grade
python3 -B journey.py prepare cursor child /tmp/skill-trace-example-01
```

`parent`、`child`、`independent`、`empty` 分别代表父项目、同仓子项目、独立仓库、无技能目录。另有 `bare` 子项目纯自然语言对照和 `transition` 双轮。输出目录必须是新路径。`expected.json` 在样例仓库之外，先于宿主运行写入。本轮另外用已核对的候选程序直接跑过 `independent` 与 `empty`，分别得到 1 个根 / 2 份 / 无同名、0 个根 / 0 份，均退出 0，树差异为空。离线测试还覆盖扫描明确未执行、证据缺失、猜对答案但缺来源、父目录额外路径和 Git 元数据写入。

实测命令使用已登录的宿主与用户级候选部署。安装说明在 PR #61 对应快照。准备匹配摘要的 wheel、插件实际绑定的 Python 及宿主配置；三个宿主各在自己的环境中运行。此项目的 Linux API 工作负载用授权的 `with-ai` 启动。Cursor 在已有登录的 Mac mini 直接运行。[候选包安装和宿主部署](https://github.com/ERerGB/skills-auditor/blob/c42b62b/docs/install.md)

```sh
# BENCH_WHEEL 和 BENCH_PYTHON 指向测试环境中已有的 wheel 与绑定解释器
batch=$(mktemp -d)
for case in child transition bare; do
  "$HOME/.codex/ai-resources/with-ai" python3 -B journey.py run codex "$case" \
    "$batch/62-codex-$case-01" --wheel "$BENCH_WHEEL" --runtime "$BENCH_PYTHON"
done
```

Claude 换为 `run claude-code`，Cursor 换为 `run cursor`，通过 `--cli` 可指定各自已安装的可执行文件。Codex 使用只读 sandbox，Claude 列出本用例的读取工具与候选包命令许可，Cursor 使用原生 sandbox 和合成工作区 trust。入口选择和用户输入由 runner 提交；生成器和 oracle 都不注入提示词。续聊使用首轮返回的特定 ID。runner 不安装插件或更改工作树中的配置。

### 复核一份收据

私有运行目录包含预期值、前快照、逐轮后快照、命令终态、原生 JSONL 与 stderr。公开收据记录原始文件逻辑名、SHA-256、从 1 开始的事件行号、脱敏后的真实回复与耗时。用同一运行编号取回私有原件即可逐项比对。宿主绝对前缀从公开回复移除，路径归一到会话 cwd；越出 cwd 的路径保留 `..`。

1. 从**用户回复**摘录 `answer.inventory`、`duplicate_names` 和所有重复项 `paths`。目录名与文件路径保留其原有精度。无同名用例还要记录回复中的 `skill_count`。
2. 独立读**工具结果**，核实绑定程序后填 `candidate_executed`，在 `scan` 中填 `project`（相对样例树）、`roots`（相对会话 cwd）、`skill_count` 和 `completed`。Claude 用 tool_use_id 关联命令与返回；Codex、Cursor 用完成事件。其它有效工具也可提供范围。缺证据填 JSON `null`。明确扫描未执行填 `completed: false`。双轮还需复核首轮返回路径和历史工具证据。
3. 将上述字段存成私有 `review.json`，执行 `python3 -B grade.py RUN_DIR review.json`。该命令计算路径集合、整树增删改、偏好摘要和两轮 ID，生成 #49 的 `expected / observed / status`。自然语言判读和命令来源需要人工核对，公开的 `first-run.json` 展示本轮的逐项标注。可用 `test_published_receipts` 离线重算全部公开判定。
