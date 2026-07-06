"""手动备份便捷接口。"""

from __future__ import annotations

from pathlib import Path

from .manager import BackupManager
from .models import BackupInfo


def manual_backup(manager: BackupManager, *, note: str = "", encrypt: bool | None = None) -> BackupInfo:
    """立即手动备份，可附带备注。"""
    return manager.create_backup(note=note or "手动备份", encrypt=encrypt)


def quick_backup(
    db_path: Path | str,
    *,
    backup_dir: Path | str | None = None,
    note: str = "",
    encrypt: bool = False,
) -> BackupInfo:
    """一行完成备份：根据数据库路径临时构建管理器并备份。

    Args:
        db_path: 数据库路径。
        backup_dir: 备份目录，缺省 ``<db 目录>/backups``。
        note: 备注。
        encrypt: 是否加密。

    Returns:
        新备份信息。
    """
    manager = BackupManager(db_path, backup_dir=backup_dir, encrypt=encrypt)
    return manager.create_backup(note=note or "快速备份", encrypt=encrypt)
