"""apex-backup — Project Apex 自动备份与恢复。

原子备份、SHA256 完整性校验、可选加密、恢复前自动安全备份、空间管理。

典型用法::

    from apex_backup import BackupManager, restore_backup

    mgr = BackupManager("~/.apex/knowledge.db")
    info = mgr.create_backup(note="考前备份")
    # ... 数据出问题时 ...
    restore_backup(mgr, info.path)   # 恢复前会自动备份当前数据
"""

from __future__ import annotations

from .auto import AutoBackupScheduler
from .exceptions import (
    BackupCancelledError,
    BackupCreateError,
    BackupError,
    BackupNotFoundError,
    BackupVerifyError,
    InsufficientSpaceError,
    RestoreError,
)
from .manager import BackupManager
from .manual import manual_backup, quick_backup
from .models import BackupInfo, BackupMetadata
from .restore import RestoreResult, preview_restore, restore_backup
from .verify import extract_db_bytes, read_metadata, verify_backup

__all__ = [
    "AutoBackupScheduler",
    "BackupCancelledError",
    "BackupCreateError",
    "BackupError",
    "BackupInfo",
    "BackupManager",
    "BackupMetadata",
    "BackupNotFoundError",
    "BackupVerifyError",
    "InsufficientSpaceError",
    "RestoreError",
    "RestoreResult",
    "extract_db_bytes",
    "manual_backup",
    "preview_restore",
    "quick_backup",
    "read_metadata",
    "restore_backup",
    "verify_backup",
]

__version__ = "0.1.0"
