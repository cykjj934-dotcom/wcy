"""备份管理：在 apex-backup 之上提供展示视图、危险操作确认与操作日志。"""

from __future__ import annotations

import shutil
from pathlib import Path

from apex_backup import BackupInfo, BackupManager
from apex_db import Database
from apex_logger import get_logger

from .exceptions import BackupViewNotFoundError, ImportBackupError
from .models import BackupView, OperationType
from .security import OperationGuard, integrity_check, log_operation

_logger = get_logger("apex.backup_ui")

BACKUP_SUFFIX = ".apexbackup"


class BackupUIManager:
    """备份管理界面后端。"""

    def __init__(
        self,
        db: Database,
        db_path: Path | str,
        *,
        backup_dir: Path | str | None = None,
        keep_days: int = 30,
        keep_count: int = 10,
        encrypt: bool = False,
        guard: OperationGuard | None = None,
    ) -> None:
        """
        Args:
            db: 业务数据库（用于统计与操作日志）。
            db_path: 要备份的数据库文件路径。
            backup_dir: 备份目录；缺省 ``<db 目录>/backups``。
            keep_days / keep_count: 保留策略。
            encrypt: 默认是否加密。
            guard: 可注入的确认令牌守卫。
        """
        self.db = db
        self.manager = BackupManager(
            db_path, backup_dir=backup_dir, keep_days=keep_days,
            keep_count=keep_count, encrypt=encrypt,
        )
        self.guard = guard or OperationGuard()

    @property
    def backup_dir(self) -> Path:
        return self.manager.backup_dir

    def create(self, *, note: str = "", encrypt: bool | None = None) -> BackupView:
        """立即备份。"""
        info = self.manager.create_backup(note=note, encrypt=encrypt)
        log_operation(self.db, OperationType.BACKUP, info.filename, detail=note)
        return self._to_view(info)

    def list_views(self) -> list[BackupView]:
        """备份列表（按时间倒序，含完整性状态）。"""
        return [self._to_view(i) for i in self.manager.list_backups()]

    def get_view(self, name: str) -> BackupView:
        """按名称获取备份视图。

        Raises:
            BackupViewNotFoundError: 备份不存在。
        """
        try:
            info = self.manager.get_backup(name)
        except Exception as exc:  # noqa: BLE001
            raise BackupViewNotFoundError(
                f"备份不存在：{name}。修复建议：用 list_views() 查看可用备份。"
            ) from exc
        return self._to_view(info)

    def delete(self, name: str, *, token: str | None = None) -> bool:
        """删除备份（危险操作，需确认令牌）。"""
        self.guard.require(token, OperationType.DELETE)
        ok = self.manager.delete_backup(name)
        log_operation(self.db, OperationType.DELETE, name, success=ok)
        return ok

    def rename(self, name: str, new_name: str) -> BackupView:
        """重命名备份。"""
        target = self.manager.rename_backup(name, new_name)
        log_operation(self.db, OperationType.RENAME, name, detail=f"→ {target.name}")
        return self.get_view(target.name)

    def export(self, name: str, destination: Path | str) -> Path:
        """导出备份到本地其他位置（下载）。"""
        dest = self.manager.export_backup(name, destination)
        log_operation(self.db, OperationType.EXPORT, name, detail=str(dest))
        return dest

    def import_backup(self, source: Path | str) -> BackupView:
        """从本地上传导入一个备份文件（校验完整性后纳入备份目录）。

        Raises:
            ImportBackupError: 文件不存在或完整性校验失败。
        """
        src = Path(source)
        if not src.exists():
            raise ImportBackupError(f"文件不存在：{src}。修复建议：确认上传路径正确。")
        if not integrity_check(src):
            raise ImportBackupError(
                f"备份完整性校验失败：{src.name}。修复建议：该文件可能损坏或非 Apex 备份。"
            )
        name = src.name if src.name.endswith(BACKUP_SUFFIX) else src.name + BACKUP_SUFFIX
        dest = self.backup_dir / name
        shutil.copy2(src, dest)
        log_operation(self.db, OperationType.IMPORT, name)
        return self.get_view(name)

    def cleanup(self) -> int:
        """按保留策略清理旧备份，返回删除数量。"""
        n = self.manager.cleanup()
        if n:
            log_operation(self.db, OperationType.DELETE, f"cleanup x{n}", detail="保留策略清理")
        return n

    def _to_view(self, info: BackupInfo) -> BackupView:
        return BackupView(
            name=info.filename, path=info.path, created_at=info.created_at,
            size_bytes=info.size_bytes, encrypted=info.encrypted, note=info.note,
            schema_version=info.schema_version, integrity_ok=integrity_check(info.path),
            stats=dict(info.stats),
        )
