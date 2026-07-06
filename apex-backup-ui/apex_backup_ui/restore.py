"""恢复界面：恢复前预览与差异、安全网恢复、恢复后校验。"""

from __future__ import annotations

from typing import Any

from apex_backup import preview_restore, restore_backup
from apex_db import Database
from apex_logger import get_logger

from .manager import BackupUIManager
from .models import OperationType, RestorePlan
from .security import log_operation

_logger = get_logger("apex.backup_ui")

# 参与「当前 vs 备份」对比的统计项（表名 → 展示名）。
_STAT_TABLES = {
    "questions": "题目", "attempts": "作答", "solutions": "解法",
    "knowledge_tags": "知识点", "memory_states": "记忆状态",
}


def current_stats(db: Database) -> dict[str, int]:
    """统计当前数据库各项数据量。"""
    stats: dict[str, int] = {}
    for table, label in _STAT_TABLES.items():
        try:
            row = db.query_one(f"SELECT COUNT(*) AS n FROM {table}")
            stats[label] = int(row["n"]) if row else 0
        except Exception:  # noqa: BLE001 - 表不存在则跳过
            continue
    return stats


def _normalize_backup_stats(raw: dict[str, Any]) -> dict[str, int]:
    """把备份元数据里的 stats 映射为展示名。"""
    out: dict[str, int] = {}
    for table, label in _STAT_TABLES.items():
        if table in raw:
            out[label] = int(raw[table])
    return out


class SafeRestore:
    """安全恢复（预览 + 安全网 + 校验）。"""

    def __init__(self, ui_manager: BackupUIManager) -> None:
        """
        Args:
            ui_manager: 备份 UI 管理器。
        """
        self.ui = ui_manager
        self.db = ui_manager.db

    def plan(self, name: str) -> RestorePlan:
        """生成恢复计划（预览备份信息 + 当前/备份数据量对比，不改动数据）。"""
        view = self.ui.get_view(name)
        meta = preview_restore(view.path)
        return RestorePlan(
            backup_name=name,
            backup_path=view.path,
            backup_created_at=meta.created_at,
            encrypted=meta.encrypted,
            integrity_ok=view.integrity_ok,
            schema_version=meta.schema_version,
            backup_stats=_normalize_backup_stats(meta.stats),
            current_stats=current_stats(self.db),
        )

    def restore(
        self, name: str, *, token: str | None = None, safety_backup: bool = True
    ) -> Any:
        """从备份恢复（危险操作，需确认令牌）。

        底层 apex-backup 已实现：校验完整性 → 恢复前自动安全备份 → 原子写入 →
        恢复后校验，失败自动回滚。

        Args:
            name: 备份名称。
            token: 确认令牌（由 ``ui.guard.issue(OperationType.RESTORE)`` 取得）。
            safety_backup: 恢复前是否自动安全备份当前数据。

        Returns:
            apex-backup 的 ``RestoreResult``。

        Raises:
            ConfirmationRequiredError: 缺少有效确认令牌。
            RestoreError: 备份损坏或恢复失败（已回滚）。
        """
        self.ui.guard.require(token, OperationType.RESTORE)
        view = self.ui.get_view(name)
        try:
            result = restore_backup(self.ui.manager, view.path, safety_backup=safety_backup)
        except Exception as exc:
            log_operation(self.db, OperationType.RESTORE, name, success=False, detail=str(exc))
            raise
        log_operation(self.db, OperationType.RESTORE, name, success=True,
                      detail=f"safety_backup={safety_backup}")
        return result
