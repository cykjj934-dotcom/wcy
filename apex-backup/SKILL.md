---
name: apex-backup
description: Project Apex 自动备份与恢复。创建/列出/删除/重命名数据库备份、校验备份完整性、从备份恢复数据（恢复前自动安全备份）、配置自动定时备份。当任务涉及备份数据库、恢复数据、或防止数据丢失时使用。
---

# apex-backup

## 何时使用

- 手动或定时备份知识引擎数据库
- 从备份恢复数据（含恢复前自动安全备份、恢复后完整性校验）
- 校验备份是否完好、查看备份列表与统计

## 核心 API

| 名称 | 说明 |
|------|------|
| `BackupManager(db_path).create_backup(note=...)` | 原子备份（校验 + 重试 + 空间检查） |
| `mgr.list_backups() / stats() / cleanup()` | 列表 / 统计 / 清理过期 |
| `verify_backup(path)` | 校验备份完整性 |
| `preview_restore(path)` | 恢复预览（时间、版本、数据量） |
| `restore_backup(mgr, path)` | 恢复（先安全备份当前数据） |
| `AutoBackupScheduler(mgr).start()` | 后台定时自动备份 |

## 约束

- 备份格式为 `.apexbackup`（ZIP：data.db + metadata.json + SHA256 校验和）。
- 加密备份用设备密钥；换设备恢复前需先导入密钥（apex-crypto）。
- 恢复会覆盖现有数据库，但默认会先创建一份「恢复前安全备份」可回退。
