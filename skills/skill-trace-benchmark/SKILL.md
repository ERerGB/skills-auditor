---
name: skill-trace-benchmark
description: 运行和复核 Skill Trace 的跨 CLI、跨环境用户旅程 benchmark；批量重复真实提问，评估每条工具轨迹的语义、扫描范围及回复，并比较分布和通过率。
---

先确定宿主、模型配置、环境、题目、候选 wheel 摘要和每组次数。使用[批跑指南](../../experiments/skill-trace-journey/batch-guide.md)中的 `batch.py run`，或接入既有 staging 收据。同一格的每次重复新建会话和合成项目；双轮题须在同一会话续问。把运行材料放在测试项目以外的私有目录。

用 `assess.py prepare` 为每条轨迹生成证据包。逐条读用户原话、工具参数、执行结果和最终回复，按指南分别评回答、范围、来源和证据支持。每个判断引用该条轨迹的事件。分清被拒的尝试、实际越界和证据缺口。保留相反样本与中断。

用 `assess.py report` 对照原定样本数。报告每格分母、可判定数、通过率、路径分布和代表性反例；标注宿主、候选和环境。仓库内的[实测批次](../../experiments/skill-trace-journey/batch-results.md)可用来校准判分。[返回根入口](../../SKILL.md)
