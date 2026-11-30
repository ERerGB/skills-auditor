# 使用 vendir 交付并注册技能

使用 vendir 在每个目标文件系统上物化一个固定目录。然后使用 Auditor 现有的 plan/apply/verify 接口将其技能注册到本地代理。无需 vendir 包装器、新的软件包清单、依赖求解器或第二锁格式。

[Potology 示例](../../config/potology-vendir/vendir.yml) 在 `9f1fd18022ecaaee14f8d2a67bf35821f48dc710` 交付完整的已提交仓库，使用 [原生锁](../../config/potology-vendir/vendir.lock.yml)。其 [Auditor 配置](../../config/potology-vendir/skills-auditor.json) 选择了 `task-handoff` 以及该工作流使用的外部 Python 模块、模式和文档。技能内部引用已由现有技能树哈希覆盖。显式文件列表是经过审核的接受范围，而非自动或通用的依赖完整性证明。

## 在目标上复现

先决条件：vendir（测试版本 0.46.3）、Skills Auditor 0.9.0 或更高版本、Git，以及兼容的 Potology Linux/Python 运行时环境，支持 SQLite FTS5（测试版本 Python 3.12 和 3.14）。源代码访问必须已通过目标授权的传输方式可用。该应用不安装运行时工具、不配置凭据，也不移动密钥。

将三个示例配置文件复制到一个**新的**部署目录。只要其注册仍在使用，保持该目录。示例宿主是一个独立的 `host/` 子目录，因此安装的链接不会被误认为是源代码自身的发现位置。

从该新的部署目录开始：

```sh
vendir sync --locked
python3 payload/tools/repo-context.py --help
python3 payload/tools/context_migration.py --help
skills-audit integrate --config skills-auditor.json --plan-out plan.json
```

审核 `plan.json`，然后应用并核验它：

```sh
skills-audit apply plan.json --receipt-out receipt.json
skills-audit verify receipt.json
```

对于一个真实存在的目标项目，在规划时仅覆盖安装根目录：

```sh
skills-audit integrate --config skills-auditor.json \
  --target-root codex=/absolute/target-project/.agents/skills --plan-out plan.json
```

当前 Codex 从 `.agents/skills` 并遵循符号链接的技能文件夹
（[官方文档](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills））。
Auditor `--target codex` 现在默认使用 `.agents/skills`；上述显式覆盖也
适用于早期默认使用 `.codex/skills`的 Auditor 版本。使用目标运行时的约定，并在注册后测试一个新的代理会话。成功的 Auditor 回执证明文件和链接状态，而非代理使用情况。

跨文件系统传输发生在 vendir 中。符号链接仅作为最终的**本地**注册，指向目标上已存在的内容。不要将源主机的绝对符号链接、计划或回执传输到另一台主机；应在那里运行 integrate/apply 以生成其本地绑定。对于临时/云环境，在环境设置期间使用持久或可重建的交付存储执行相同步骤。Linux 容器验收及随后专门的 GitHub Codespaces 实验是独立的证据集；详见[云报告](../../experiments/vendir-potology/CLOUD.md)
以了解工具端的可见性、恢复结果和限制。


## 更新与恢复

准备一个包含下一个审核过的本地配置和锁的新目录。运行本地 vendir、项目行为检查，然后针对相同主机根目录生成新的 Auditor 计划。审查并应用链接替换。不要同步已被安装技能引用的目录：那会在集成计划应用前更改实时内容。保留之前的目录和本地锁以恢复其版本并生成新的本地注册计划。

恢复仍需固定的源对象。测试的历史恢复案例中不要使用浅层 Git 深度：早期实验表明在源分支前进后无法获取旧的锁定提交。本地锁解析、源保留、凭证和下载失败仍是 vendir/传输问题。跨主机没有通用的事务回滚机制。


## 依赖接受与限制


`--require-file` （或 `required_files`）在现有计划中捕获字节和权限。应用阶段会拒绝缺失或更改的依赖项，且在写入注册条目前进行检查。回执验证继续检查它们，包括技能目录外的文件。配置和本地锁也可以被选为普通必需文件；Auditor 从不解析或重新生成它们。

未包含在此显式列表中的上游文件则不受此检查。运行时二进制文件、环境提供的 Python 导入、网络服务、语义正确性、签名以及执行工作流的权限需要各自的检查。Auditor 从不执行不可信包中的命令作为安装钩子。

实时的[验收工具](../../experiments/vendir-potology/agent_probe.py)跨文件系统运行本地锁定交付，将注册应用于新主机，删除外部模块作为负控制，并以只读临时模式调用目标现有的 Codex CLI。它请求代理发现 `$task-handoff`，读取其指令/模板，执行清单并检索精确的公共 Potology 记录。检查工具调用事件和最终输出；仅进程退出不足以判断。该工具是测试夹具，而非生产环境管理器。

私有运行证据包括提示和代理事件，保存在版本控制之外。探针清理临时主机和负载；其保存的回执描述的是历史测试，而非持续激活的安装。未移动源任务，未更改钩子信任，也未声明本地会话恢复或完整任务交接接受。

现场测试暴露了一个有用的区别：交付到 `/dev/shm` 通过了 Auditor 的核验，并出现在代理的目录中，但代理的 shell 有一个单独的 `/dev/shm` 挂载点，无法读取该技能。请使用目标工具文件系统命名空间内可见的存储。修正后的探针使用临时宿主的覆盖文件系统，与 ext4 源不同。无需放宽代理的隔离。之前的两个容器实验分别验证了 ext4 到 tmpfs 的锁定恢复；这些是不同的接受声明。

## 环境接受和托管安装

从目标代理的工具内部解析存储，而不仅仅是配置 shell。核验目录发现、已安装技能及其依赖项的成功读取，以及带有输出证据的有限有用命令。登录 shell 可能重置当前工作目录时，使用显式工作目录和独立命令。保留失败尝试；在不削弱成功条件的情况下重试受影响的接受。

对于重建，记录提供者身份和容器信息的前后状态，分别保留本地输入/源对象，并要求旧的临时交付不存在。使用相同的锁恢复，比较所有必需内容和可执行位，生成新的本地注册，并重复代理接受。整体实例替换和原地重建是不同的结果。不要将身份验证作为技能包的一部分复制，也不要假设旧批准授权新宿主。

此示例使用遗留集成到全新宿主根目录。现有托管根目录仍归 [托管生命周期](managed-lifecycle.md) 所有；遗留写入在其边界处失败。其快照不能替代完整的仓库布局：仅快照任务交接可能破坏其外部相对依赖关系。不要声称 `required_files` 扩展了托管快照，或该方案实现了跨宿主生命周期事务。保持交付和激活分离。
