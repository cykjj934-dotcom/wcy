# apex-backup-ui

Project Apex 第8批 · 模块 33 —— **备份恢复 UI 后端**。

在 apex-backup 之上提供完整的备份恢复用户界面后端，数据安全有保障。

## 功能

- **备份管理**：列表（大小/时间/加密/完整性）、立即备份、删除、重命名、导出、导入
- **自动备份**：开关、间隔、保留策略、加密
- **安全恢复**：恢复前预览差异、自动安全网备份、恢复后校验（失败自动回滚）
- **数据安全**：AES-256 加密、SHA256 完整性校验、危险操作二次确认、操作日志

## 快速上手

```python
from apex_backup_ui import BackupUIManager, SafeRestore, OperationType

mgr = BackupUIManager(db, db_path="~/.apex/knowledge.db")
view = mgr.create(note="手动备份")
print(view.size_human, view.status_label)

# 安全恢复（危险操作，需确认令牌）
plan = SafeRestore(mgr).plan(view.name)
print(plan.diffs)                          # {'题目': (当前, 备份), ...}
token = mgr.guard.issue(OperationType.RESTORE)
SafeRestore(mgr).restore(view.name, token=token)   # 自动安全网 + 校验 + 回滚
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `manager.py` | 备份管理 + 视图 + 日志 |
| `auto.py` | 自动备份配置与调度器构建 |
| `restore.py` | 安全恢复（预览/差异/安全网） |
| `security.py` | 确认令牌、操作日志、完整性校验 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-backup-ui/tests
```
