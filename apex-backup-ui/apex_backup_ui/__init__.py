"""apex-backup-ui — Project Apex 备份恢复 UI 层。

在 apex-backup 之上提供完整的备份恢复后端：备份列表视图（大小/时间/加密/完整性）、
立即备份/删除/重命名/导出/导入、自动备份配置、安全恢复（预览+差异+安全网+校验）、
危险操作二次确认与操作日志。

典型用法::

    from apex_backup_ui import BackupUIManager, SafeRestore, OperationType
    mgr = BackupUIManager(db, db_path)
    view = mgr.create(note="手动备份")
    plan = SafeRestore(mgr).plan(view.name)
    token = mgr.guard.issue(OperationType.RESTORE)
    SafeRestore(mgr).restore(view.name, token=token)
"""

from __future__ import annotations

from .auto import build_scheduler, config_from_app, next_backup_eta, retention_summary
from .exceptions import (
    BackupUIError,
    BackupViewNotFoundError,
    ConfirmationRequiredError,
    ImportBackupError,
)
from .manager import BackupUIManager
from .models import (
    AutoBackupConfig,
    BackupView,
    OperationLogEntry,
    OperationType,
    RestorePlan,
    human_size,
)
from .restore import SafeRestore, current_stats
from .security import (
    OperationGuard,
    get_operation_log,
    integrity_check,
    log_operation,
)

__all__ = [
    "AutoBackupConfig",
    "BackupUIError",
    "BackupUIManager",
    "BackupView",
    "BackupViewNotFoundError",
    "ConfirmationRequiredError",
    "ImportBackupError",
    "OperationGuard",
    "OperationLogEntry",
    "OperationType",
    "RestorePlan",
    "SafeRestore",
    "build_scheduler",
    "config_from_app",
    "current_stats",
    "get_operation_log",
    "human_size",
    "integrity_check",
    "log_operation",
    "next_backup_eta",
    "retention_summary",
]

__version__ = "0.1.0"
