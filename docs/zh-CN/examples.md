# 示例与常用命令

接入宿主时，使用生成计划、应用和核验的完整流程。下面的底层命令适用于诊断与维护。

## 发现并固定工作区目录版本

使用 0.13.0 客户端时，先向管理员取得 HTTPS 目录地址和工作区标识，分别设置为 `REGISTRY_ORIGIN` 和 `WORKSPACE`。在需要接入的客户端登记：

```sh
skills-audit workspace catalog enroll --origin "$REGISTRY_ORIGIN" --workspace "$WORKSPACE"
```

通过已有的已认证渠道把打印的凭据**摘要**交给管理员，保管好本地凭据文件。等待管理员完成绑定，再运行第一条命令发现目录。将选定版本的摘要设为 `SHA256`。生成计划前，请先注册目标项目，并将已发布的源 ID 加入其基线；用项目名替换 `project-a`。

```sh
skills-audit workspace catalog discover
skills-audit workspace catalog resolve --pin "$SHA256"
skills-audit workspace catalog plan project-a --pin "$SHA256" --plan-out reviewed.json
```

审核 `reviewed.json` 后再决定是否应用。[固定版本的目录指南（英文）](https://github.com/ERerGB/skills-auditor/blob/v0.13.0/docs/workspace-catalog.md)

## 把一个技能源接入一个宿主

```bash
skills-audit integrate --source canonical/skills --target codex
```

输出会列出已保存的计划路径和应用该计划的确切命令。

## 从仓库配置接入

```bash
cp config/skills-auditor.integration.example.json skills-auditor.json
skills-audit integrate
```

## 指定全局或自定义根目录

```bash
skills-audit integrate \
  --source canonical/skills \
  --target cursor@global \
  --target-root acme="$HOME/.acme/skills"
```

## 生成机器可读的计划

```bash
skills-audit integrate \
  --source canonical/skills \
  --target codex \
  --format json \
  --plan-out .skills-auditor-local/plan.json
```

即使计划中有待执行的更改，JSON 模式也会返回 `0`。请检查 `summary.changes`；常规差异不代表进程失败。

## 检查一个安装目录

```bash
skills-audit audit --skills-dir "$HOME/.cursor/skills"
```

## 检查多个安装目录

```bash
skills-audit audit \
  --skills-dir "$HOME/.cursor/skills" \
  --skills-dir "$HOME/.claude/skills" \
  --fail-on-duplicate-names
```

## 修复元数据

```bash
skills-audit metadata-repair \
  --platform codex \
  --skills-dir "$HOME/.codex/skills"
```

先审核计划。确认要直接修改源文件时，再加上 `--apply` 运行。

## 审计技能发现策略

```bash
skills-audit audit-discovery \
  --profile-file config/discovery-profile.gstack-multiplatform.example.json \
  --fail-on-conflict \
  --fail-on-hash-conflict
```

## 使用旧版映射同步

```bash
skills-audit sync \
  --skills-dir "$HOME/.cursor/skills" \
  --map-file config/sources.example.json
```

已有人工维护映射的环境仍可使用这种同步方式。新接入建议使用 `integrate`，让应用步骤读取带版本的计划。

## 记录委派任务的执行台账

```bash
skills-audit ledger-create --run-id run-1 --source orchestrator --mode dry-run

skills-audit ledger-upsert \
  --run-id run-1 \
  --id integration-plan \
  --class artifact \
  --locator .skills-auditor-local/plans/<plan-id>.json \
  --owner skills-auditor \
  --status preserved

skills-audit ledger-check --run-id run-1
skills-audit ledger-summary --run-id run-1
```
