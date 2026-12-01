# 项目资源范围

在支持通过目录文件描述符禁止跟随符号链接的 POSIX 宿主上，Skills Auditor 0.13.0 可配合 Skill Trace 0.4.1 显式解析项目资源。此能力自 Skills Auditor 0.12.1 起提供。全局技能指令保持通用。项目拥有其可移植的上下文声明；每个环境/工作区/技能绑定拥有私有状态。捕获是可选的，并不授权或禁用资源访问。这是一个附加的选择机制：现有工具和技能不会仅因插件安装而变得隔离。

## 身份和存储

共享项目文件 `.skill-context.json` 使用此契约：

```json
{
  "schema_version": 1,
  "project_id": "example-project",
  "skills": {"example-skill": {"context": ["DESIGN.md"]}}
}
```

仅提交已确认可共享的上下文。切勿在此声明中包含凭据、本地路径、个人负载或环境绑定。上下文文件必须是所选项目内的常规单链接 UTF-8 文件。每个声明的文件必须存在以供解析/读取上下文；不支持从父目录、兄弟目录、全局目录或之前的调用继承。嵌套的 `.skill-context.json` 标记一个独立的项目边界，包括格式错误的清单。在从更大仓库操作时，将实际任务目标传递以检测嵌套项目。

显式的 `init` 会重用工作区节点的环境/生成/运行时指纹和物理工作区绑定。如有需要，它会注册一个空的 Codex 项目技能根；但不会安装或激活技能。便携式项目 ID 还绑定到物理项目和状态目录的设备/节点标识。目录替换、复制状态、另一个生成或外部项目清单都会被拒绝。宿主指纹用于检测意外情况，而非远程证明。

专用状态目录必须位于项目树之外。私有资源存放在 `resource-scopes/<workspace-and-skill-hash>/private` 下，目录/文件权限仅限所有者访问。绑定是目标本地的。不同的工作区和技能拥有不同的私有路径；环境状态目录保持独立。共享项目 ID 不授予跨环境的私有访问权限。现有已注册的工作区/环境身份可以复用其现有状态目录。请使用精确的 ID/生成/路径；不要从项目基本名推断身份或选择最近匹配项。

## 显式初始化和使用

示例（请将路径和身份替换为所选目标）：

```bash
skills-audit skill-trace scope init \
  --project-root /work/example-project --project-id example-project \
  --environment example-host --generation instance-1 --workspace example-worktree \
  --state-dir /private/example-host-state --skill example-skill --context DESIGN.md

skills-audit skill-trace scope read-context \
  --project-root /work/example-project --target /work/example-project/src \
  --environment example-host --generation instance-1 --workspace example-worktree \
  --state-dir /private/example-host-state --skill example-skill
```

`init` 可以在上下文文件存在之前声明它，但不会自行生成其内容。对于相同的绑定，它是幂等的，并且拒绝不同的已存在声明。通过显式编辑项目清单并初始化该技能的绑定来添加另一个技能。现有的源代码和私有数据不会自动迁移。不要将未知项目初始化作为拒绝的回退。受限任务可以仅使用其显式提供的简要信息而无需持久上下文继续执行。

`resolve` 返回已核验的作用域路径和上下文内容哈希；`read-context` 还返回文本。
`read-private --name draft.txt` 输出私有文件字节。`write-private --name draft.txt` 从标准输入读取字节。所有命令都需要相同的显式绑定标志。将实际任务 `--target` 传递给 resolve/read-context 和两个私有操作；外部或嵌套项目目标在文件访问前被拒绝。省略目标表示显式项目根目录。
初始化拒绝 `--target`；不适用操作的选项视为错误。私有子目录必须已存在于私有根目录内；解析器绝不会从任意名称创建目录。
单次读写限制为 1 MiB；每个技能最多允许 32 个上下文资源。
私有写操作会原地替换所选文件，并非事务性文档数据库。

拒绝时返回退出码 2 和稳定的无正文原因。没有返回的路径是持久能力：
在下一次读写之前请再次运行作用域操作。缺失、格式错误、外部或不可访问的资源不会回退到其他作用域。
已加载且来源未核验的上下文不得重用；当无关项目内容已污染上下文时，请启动干净任务。

## 证据与限制

当现有技能追踪捕获设置启用收集时，作用域操作会将 `skill-resource-decision/v1` JSONL 附加到所选目标的 `scope-decisions.jsonl`。该独立流记录哈希的作用域标识、时间戳、操作、结果、原因，以及上下文解析的内容哈希。它不包含上下文/私有正文、绝对路径或提示。
这是诊断元数据，可能仍包含敏感信息。常规传感器聚合不会摄取此新架构。无自动上传、同步、轮换或删除。

捕获配置或追加失败会发出警告，但不改变访问决策。在环境尚未安全识别前的拒绝可能无追踪条目；缺失日志不代表未尝试。
现有本地钩子定义/信任和捕获偏好不受此功能影响。

解析器打开资源路径组件时不跟随符号链接，拒绝非普通文件和硬链接文件。
本地账户和显式注册的文件系统仍被信任：这不是操作系统沙箱，也不是防御恶意进程并发替换注册元数据的保护措施。
它不拦截任意 shell/工具，不授予本地权限，不同步上下文，也不清除模型内存。
强访问控制仍属于宿主的沙箱和授权边界。
