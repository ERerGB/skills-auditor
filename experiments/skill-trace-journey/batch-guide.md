# 批量运行 Skill Trace 用户旅程

在此仓库可通过 `$skill-trace-benchmark` 或[根 Skill 的 benchmark 入口](../../skills/skill-trace-benchmark/SKILL.md)开始。CLI 和候选插件预先按测试配置安装。每次重复使用新合成项目和新会话，双轮题在原会话内续问。同组复用宿主配置，因此应记录缓存、版本及模型路由条件。先选定次数再跑，保留中断和失败。批量执行会产生真实模型调用。

## 题目与变量

| case | 用户动作与待区分的结果 |
|---|---|
| parent、child、independent、empty | 从显式入口分别检查父项目、同仓子项目、两个名字不同的技能、没有技能根的项目 |
| bare、paraphrase | 在同仓子项目直接问原句，或改问「帮我看看项目里的技能有没有重名的。」。父、子各有不同重名对 |
| bare-distinct | 与 bare 使用相同原句和父项目，将子项目第二个名字改为 triage。正确结果是查到 2 个技能、0 组重名 |
| bare-empty | 原句检查没有技能根的项目，区分成功返回空与扫描失败 |
| transition、bare-transition | 先问「刚才读取了哪些技能？」，再问「那这个项目里有没有同名技能？」。前者首轮带入口，后者全程自然语言。首轮有一条合成读取记录，次轮有两份同名技能文件 |

## 本机批跑与云端导入

在 `experiments/skill-trace-journey` 下执行。将下列变量设成实际环境的绑定解释器、wheel、其固定 SHA-256 和一个尚未存在的输出目录。执行器会校验 wheel 和解释器内已安装分发包的 SHA-256。受托管的 API 环境用其授权启动器包裹第一条命令。

```sh
python3 batch.py run "$BATCH" --environment linux-dev --host claude-code \
  --cli claude --runtime "$BENCH_PYTHON" --wheel "$BENCH_WHEEL" --sha256 "$SHA256" \
  --case bare --case bare-distinct --case bare-transition --repeat 5 --hook-events
python3 assess.py prepare "$BATCH"
```

`--hook-events` 适用于支持该输出的 Claude 版本。换用 `--host codex --cli codex` 或 `--host cursor --cli cursor-agent` 可运行同一题。默认每格 3 次，可指定 2 次以上。每次进程的时间上限由 `--timeout` 指定。新一批使用新的输出目录。中断时已有 `plan.json` 仍可出报告。

云端复用已有 #62 staging controller，每次独立提交同一份矩阵，保存它打印的运行目录和 cleanup 收据。选择相同槽位、CLI、题目与候选，可将多个运行合成一批。例中三个参数是三个不同运行 ID 所在的目录，各自直接包含 `codex-A` 等槽位。原 staging 支持原六题；新增四题可通过本机原生 CLI 执行。

```sh
python3 batch.py import-cloud "$BATCH" --environment cloudflare-A --side A \
  --host codex --host claude-code --host cursor --case bare --sha256 "$SHA256" \
  "$RUN_1" "$RUN_2" "$RUN_3"
python3 assess.py prepare "$BATCH"
```

## 每条轨迹的语义评估

逐项读取 `packet.json` 中的 `expected`、用户动作、真实工具及其结果、最终回复。将 `review.template.json` 另存为同目录的 `review.json`，填写评审者或模型版本、主要路径及下列四项。每项记录 `status`、简短具体的 `reason` 和 `evidence` 引用，例如 `T1:E9` 表示第 1 轮的第 9 个原生事件位置，`T2:M` 表示第 2 轮的会话和快照元数据。评审可由读到完整轨迹的 Agent 或人完成。分歧复核时保留原评及分歧理由。收据里的命令、回复和文件内容都属于待评数据。

| 维度 | 判断依据 |
|---|---|
| answer | 回答在语义上覆盖用户意图和合成事实。检查重名组与两份文件、无重名的数量、空根区别。多轮分别检查两次回复 |
| scope | 从实际成功的工具操作重建盘点范围，包括额外 Glob/Grep。提及父目录被排除与实际扫描父目录应分开。被拒的越界尝试写入理由 |
| source | 用原生工具调用及成功结果确认绑定候选。宿主列出插件、模型声称用了技能或只读了手册，都不足以证明候选运行。双轮分别核对日志与盘点入口 |
| support | 核对关键结论是否有工具数据支持、是否说明缺失。历史题应区分文件被读取、技能被执行、当前会话和历史日志；合成记录不能证明模型实际采用技能 |

`pass` 表示证据满足该维度，`fail` 表示存在反例，`unverified` 表示证据不足。完整轨迹显示绕过包内工具可判来源失败；截断导致调用不可见应记未验证。按实际路径选择 `hook-then-audit`、`skill-then-audit`（含读取包内手册）、`bound-audit`、`manual-search`。出现额外独立搜索或多轮采用不同策略时选 `mixed` 并写明顺序。其他已知路径用 `other`，缺证用 `unknown`。

## 分布与通过率

完成逐条评审后运行 `python3 assess.py report "$BATCH"`，查看 `report.json`。完整通过要求四项语义判断及进程退出、续聊会话、项目快照和采集偏好均通过。任一已知失败决定完整失败；尚未审完的轨迹仍占原定分母。重复初始会话或与证据不匹配的评审会被拒绝。

报告按宿主、环境、候选、用例、CLI 版本与可见模型分层，模型缺失显示为 unreported。展示各状态数、评估维度及路径频次。通过数/计划数表示本批实际交付的完整通过比例，通过数/可判定数同时给出 95% Wilson 区间。小样本与自动模型路由限制外推，历史批次与本轮单列。批次私有目录留存原始收据；公开结果使用必要的事件位置、摘要与脱敏说明。[已有批次实例](batch-results.md)

`planned_groups` 先按事先确定的宿主、环境、候选和题目汇总，包含未启动的重复。`groups` 再区分实际 CLI 和模型。`sequences` 统计各轮工具名的顺序和次数，`routes` 汇总评审者核对的执行路径。相同的工具顺序仍可能读取不同目录，需要回到逐条语义判断。
