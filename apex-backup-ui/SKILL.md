---
name: apex-backup-ui
description: Project Apex 备份恢复 UI 后端。备份列表视图（大小/时间/加密/完整性）、立即备份/删除/重命名/导出/导入、自动备份配置、安全恢复（预览+差异+安全网+校验）、危险操作二次确认与操作日志。当任务涉及备份管理、数据恢复、备份界面时使用。
---

# apex-backup-ui

## 何时使用

- 备份管理界面（列表、立即备份、删除、重命名、导出、导入）
- 自动备份配置与保留策略
- 安全恢复（恢复前预览差异、自动安全网备份、恢复后校验）
- 危险操作二次确认、操作日志

## 核心 API

| 名称 | 说明 |
|------|------|
| `BackupUIManager(db, db_path).create/list_views/get_view` | 备份管理 |
| `.delete(name, token=)` / `.rename / .export / .import_backup / .cleanup` | 备份操作 |
| `SafeRestore(mgr).plan(name)` | 恢复计划（当前 vs 备份差异） |
| `SafeRestore(mgr).restore(name, token=, safety_backup=)` | 安全恢复 |
| `config_from_app(app_config)` / `build_scheduler / retention_summary` | 自动备份 |
| `OperationGuard().issue/require` | 危险操作确认令牌 |
| `log_operation / get_operation_log` | 操作日志 |
| `integrity_check(path)` | 完整性校验 |

## 数据安全

- 备份加密（AES-256，复用 apex-backup）+ 完整性校验（SHA256）
- 危险操作（删除/恢复/清空）需 `OperationGuard` 一次性确认令牌
- 恢复前自动安全备份当前数据（apex-backup 内置），失败自动回滚
- 操作日志：谁、何时、做了什么、成功与否

## 约束

- 本模块是 apex-backup 的 UI 后端，恢复的安全网/校验/回滚由 apex-backup 实现。
- 备份的库为文件型（db_path 指向 .db 文件）；操作日志存 `system_config`（`backup_ui:oplog`），不改 schema。
- 确认令牌一次性、与操作类型绑定，缺失/不匹配抛 `ConfirmationRequiredError`。
