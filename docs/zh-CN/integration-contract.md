# 集成协议

高级接口有一个状态转换：

```text
Integration Spec → immutable Plan → Apply → Receipt → Verify
```

它的存在是为了让操作员能够审核将要执行的确切文件系统操作。高级的
`sync` 和 `sync-discover` 命令仍然作为较低级的原语可用。

本页描述兼容的旧版 live-link v1 协议。有关不可变快照、
持久失效、稳定安装身份和显式崩溃恢复，请参见单独的
[托管生命周期契约](managed-lifecycle.md)。现有的回执不会被静默重新解释。

## 核心不变量

`skills-audit apply` 从不发现源或重建操作。它接受一个
`skills-auditor-plan/v1` 文件并核验：

- 计划内容仍然匹配其 `plan_id`；
- 每个记录的源树仍具有已审核的 SHA-256 哈希；
- 每个明确要求的依赖文件仍具有已审核的字节和权限；
- 每个受影响的目标条目仍具有已审核的缺失、文件、目录或符号链接状态；
- 每个保留的归档目标仍然缺失；
- 每个操作指向具有相同别名和树哈希的源记录。

如果初始预检发现任何预条件发生变化，apply 会在开始文件系统写入之前退出 `3`。预条件也会在每个操作时重新检查：较晚的 `stale_plan` 可能发生在较早操作完成之后。在任一情况下，检查当前状态，然后生成并审核新的计划。

## 集成规范

仓库配置是可选的。当当前目录存在 `skills-auditor.json` 时，
`integrate` 会自动加载它。

```json
{
  "schema_version": "skills-auditor-integration/v1",
  "project_root": ".",
  "sources": ["canonical/skills"],
  "targets": ["cursor", "claude-code", "codex"],
  "metadata_platform": "codex"
}
```

配置中的路径相对于 `project_root`，它本身相对于配置文件解析。CLI `--source` 和 `--target` 列表替换对应的配置列表。

可选的 `required_files` 列出技能目录外的依赖文件，例如
`["payload/tools/context_protocol.py", "vendir.yml", "vendir.lock.yml"]`。CLI `--require-file PATH`
是可重复的，提供时替换该列表；CLI路径从工作目录解析。
这些是操作员明确选择的文件，而非推断的导入或依赖求解器。
路径在规划时解析为规范文件；别名不单独监视。
安装根目录内的目录和文件会被拒绝。引用的文件需要保持为这些规范路径下的常规文件。
包含工作流所需的每个外部文件，并单独运行项目行为检查。参见[vendir 配方](vendir-integration.md)。

目标接受以下形式：

| 形式 | 含义 |
| --- | --- |
| `codex` | 内置项目根 `.agents/skills` |
| `codex@global` | 内置全局根 `~/.agents/skills` |
| `--target-root acme=.acme/skills` | 显式自定义环境根 |
| `{"environment":"acme","root":".acme/skills"}` | JSON规范中的自定义根 |

内置环境名称为 `cursor`, `claude-code`, `codex`，以及显式选择的 `grok`。高级集成要求源和目标根不相交，并拒绝包含彼此的目标根。使用精确的规范源树，而不是让工具在源内安装或从安装命名空间内源。

内置的 `codex` 目标使用本地 `.agents/skills` 根。遗留的 `.codex/skills`
根仍然是发现源；现有注册不会自动移动。要有意安装到遗留根，使用 `--target-root codex=/path/to/.codex/skills`。保持规范源在所选安装根之外，例如在 `canonical/skills`。

模板：[`../config/skills-auditor.integration.example.json`](../../config/skills-auditor.integration.example.json).

## 计划

直接创建计划：

```bash
skills-audit integrate --source canonical/skills --target codex
```

或者使用仓库配置：

```bash
skills-audit integrate
```

该命令退出 `0` 无论计划是否包含更改或仅包含 `noop` 操作。计划被原子性地写入到 `.skills-auditor-local/plans/<plan-id>.json` 除非提供了 `--plan-out` 。

`plan_id` 是整个计划内容的校验和，除了 `plan_id` 本身和仅输出的
`plan_path`。源快照涵盖目录结构、常规文件字节和权限位，以及字面符号链接目标。解析到技能树外部的源符号链接会被拒绝，因此哈希从不声称覆盖无限制的外部内容。校验和检测意外或过时的编辑；它不是签名或授权令牌。

当选择了必需文件时，计划会嵌入一个可选的 `dependencies` 规范的
`path`内容 `sha256`和权限 `mode`数组。这些快照参与现有计划的校验和，并被复制到回执中。Apply 会在写入前、每个操作前以及完成时检查它们。它们是部署观察，而不是第二个包锁或文件来自可信发布者的证明。源解析和版本锁定仍由 vendir 负责。

## 应用和回执

将 `integrate` 输出的计划文件路径原样传给下一条命令：

```bash
skills-audit apply .skills-auditor-local/plans/<plan-id>.json
```

成功时，在 `.skills-auditor-local/receipts/` 下原子地应用写入 `skills-auditor-receipt/v1`。对于现有的本地条目，计划会在应用重命名前记录一个确切的、当前缺失的 `<name>.archived-<timestamp>` 目标。

所有根目录的所有前置条件都会在第一次写入前检查；每个操作的源、目标和保留归档会在该操作之前立即重新检查。替换和归档/链接操作在其链接创建失败时尝试本地回滚。跨根目录的独立文件系统操作无法实现全局原子性，且较早完成的操作在后续操作失败时不会自动撤销。当文件系统仍允许时，应用会写入包含已完成、已核验操作和错误的失败回执。

v1 回执是结果记录，而非预写执行日志。只有在操作后检查通过后，操作才会被添加到 `results`：失败的操作即使 `results` 为空，也可能已经更改了文件系统。回执不提供崩溃恢复，也不能证明未列出的目标未被更改。如果回执存储本身失败，命令会明确报告。保留可用证据，并在准备重试前审核计划中的每个目标和保留归档。

## 核验

在应用后或持续集成中核验回执：

```bash
skills-audit verify .skills-auditor-local/receipts/<receipt-id>.json
```

核验检查每个回执条目仍然解析到预期的源，并且每个完整的源树仍然具有应用的哈希。它不会拒绝目标根中无关的额外条目。输出还包括一个`approval`对象。干净、完成的回执报告`valid`和`requires_reapproval: false`；失败的回执、目标链接漂移或源树漂移报告`invalidated`，设置`requires_reapproval: true`，并列出稳定的、去重的失败核验代码。

批准绑定到确切的已审核版本和目标状态，而不是永久绑定到技能名称。失效后，为当前状态生成并审核新计划，然后明确批准其应用。一个`noop`计划仍然需要此明确应用才能为更改的源版本发出新回执；仅规划不会续期批准。

v1 `approval`对象是当前版本匹配结果，而非持久化的撤销记录。核验不会修改回执或记忆过去的失败。如果恢复了原始已审核树和目标状态，相同的完成回执可以再次报告`valid`。核验不会恢复文件、回滚版本或批准不同版本。

核验不证明运行时行为或语义技能安全。已安装条目仍为活动符号链接，因此核验可以检测源更改，但无法防止宿主在核验运行之间使用它。

带依赖的回执还核验所选文件的字节和权限。缺失、更改、不可读或被符号链接替代的文件以`required_file`核验失败并退出`3`。没有这些可选字段的旧计划/回执保留其原始含义；它们不会自动获得依赖覆盖。较旧的审计器版本会拒绝新字段，而不是静默忽略核验。请使用支持此扩展的版本生成、应用和核验。

## 机器接口

每个高级命令接受`--format json`。参数解析成功后，JSON模式向stdout写入恰好一个JSON对象，并将执行诊断保留在该对象内；人工诊断使用stderr。解析器使用错误保留标准`argparse` stderr输出并退出`2`。

| 退出码 | `integrate`, `apply` 和 `verify` 的含义 |
| --- | --- |
| `0` | 命令完成；计划可能包含更改或`noop`操作 |
| `2` | 参数、配置、模式、路径或环境名称无效 |
| `3` | 合约失败：冲突、过时计划、应用核验失败或回执核验失败 |

版本化JSON模式随包发布：

新的核验输出始终包含`approval`。v1核验模式将该属性设为可选，以便早期v1版本生成的核验文档保持有效。

- [`integration-spec-v1.schema.json`](../../skills_auditor/schemas/integration-spec-v1.schema.json)
- [`integration-plan-v1.schema.json`](../../skills_auditor/schemas/integration-plan-v1.schema.json)
- [`integration-receipt-v1.schema.json`](../../skills_auditor/schemas/integration-receipt-v1.schema.json)
- [`integration-verification-v1.schema.json`](../../skills_auditor/schemas/integration-verification-v1.schema.json)
- [`error-v1.schema.json`](../../skills_auditor/schemas/error-v1.schema.json)
