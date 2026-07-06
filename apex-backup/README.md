# apex-backup

Project Apex 的自动备份与恢复模块。原子备份、SHA256 校验、加密备份、安全恢复、空间管理。

## 特性

- **原子备份**：先写临时文件、自检通过后再 `os.replace`，断电/崩溃不产生损坏成品。
- **完整性校验**：每个备份内置 SHA256 校验和，恢复前先验证，损坏的自动跳过。
- **一致性快照**：用 SQLite 在线备份 API，运行中也能拿到一致快照。
- **安全恢复**：恢复前自动备份当前数据，恢复后做完整性校验，失败自动回滚。
- **可选加密**：备份内容可用设备密钥 AES-256-GCM 加密。
- **失败重试**：创建失败自动重试（间隔递增）。
- **空间管理**：备份前检查空间（需 2×），不足时按配置自动清理最旧备份。
- **自动调度**：`AutoBackupScheduler` 按间隔后台备份，错过定时点也会补做。
- **可取消**：批量操作支持 `cancel_check` 中途取消。

## 备份格式 `.apexbackup`

一个 ZIP 容器：`data.db`（或加密的 `data.db.enc`）+ `metadata.json`（时间、版本、数据量、备注、校验和、加密标记）。

## 快速上手

```python
from apex_backup import BackupManager, restore_backup, AutoBackupScheduler

mgr = BackupManager("~/.apex/knowledge.db", keep_days=30, keep_count=10)
info = mgr.create_backup(note="考前备份")     # 原子 + 校验 + 重试

# 自动备份（后台线程，每 24h）
sched = AutoBackupScheduler(mgr, interval_hours=24)
sched.start()

# 出问题时恢复（恢复前会自动备份当前数据）
restore_backup(mgr, info.path)
```

## 测试

```bash
uv run pytest apex-backup/tests
```
