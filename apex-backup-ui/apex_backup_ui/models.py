"""apex-backup-ui 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class OperationType(str, Enum):
    """需记录/确认的操作类型。"""

    BACKUP = "backup"
    DELETE = "delete"
    RENAME = "rename"
    RESTORE = "restore"
    IMPORT = "import"
    EXPORT = "export"
    CLEAR = "clear"

    @property
    def is_dangerous(self) -> bool:
        """是否为需二次确认的危险操作。"""
        return self in (OperationType.DELETE, OperationType.RESTORE, OperationType.CLEAR)


def human_size(size_bytes: int) -> str:
    """把字节数格式化为人类可读大小。

    Examples:
        >>> human_size(1536)
        '1.5 KB'
    """
    size = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"  # pragma: no cover - 循环已覆盖


@dataclass(slots=True)
class BackupView:
    """备份的展示视图。"""

    name: str
    path: str
    created_at: str
    size_bytes: int
    encrypted: bool
    note: str
    schema_version: int
    integrity_ok: bool
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def size_human(self) -> str:
        return human_size(self.size_bytes)

    @property
    def status_label(self) -> str:
        return "✅ 完好" if self.integrity_ok else "⚠️ 校验失败"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "created_at": self.created_at, "size": self.size_human,
            "encrypted": self.encrypted, "note": self.note,
            "schema_version": self.schema_version, "integrity_ok": self.integrity_ok,
            "stats": self.stats,
        }


@dataclass(slots=True)
class AutoBackupConfig:
    """自动备份配置视图。"""

    enabled: bool = True
    interval_hours: int = 24
    keep_days: int = 30
    keep_count: int = 10
    encrypt: bool = False

    def summary(self) -> str:
        if not self.enabled:
            return "自动备份：已关闭"
        return (
            f"自动备份：每 {self.interval_hours} 小时一次，"
            f"保留最近 {self.keep_count} 个 / {self.keep_days} 天"
            + ("（加密）" if self.encrypt else "")
        )


@dataclass(slots=True)
class RestorePlan:
    """恢复计划（恢复前的预览与差异）。"""

    backup_name: str
    backup_path: str
    backup_created_at: str
    encrypted: bool
    integrity_ok: bool
    schema_version: int
    backup_stats: dict[str, int] = field(default_factory=dict)
    current_stats: dict[str, int] = field(default_factory=dict)

    @property
    def diffs(self) -> dict[str, tuple[int, int]]:
        """各项数据的 (当前, 备份) 对比。"""
        keys = set(self.backup_stats) | set(self.current_stats)
        return {
            k: (self.current_stats.get(k, 0), self.backup_stats.get(k, 0))
            for k in sorted(keys)
        }

    @property
    def safe(self) -> bool:
        """备份完整即可安全恢复。"""
        return self.integrity_ok


@dataclass(slots=True)
class OperationLogEntry:
    """一条操作日志。"""

    timestamp: str
    operation: str
    target: str
    success: bool
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp, "operation": self.operation, "target": self.target,
            "success": self.success, "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OperationLogEntry":
        return cls(
            timestamp=str(data.get("timestamp", "")), operation=str(data.get("operation", "")),
            target=str(data.get("target", "")), success=bool(data.get("success", True)),
            detail=str(data.get("detail", "")),
        )
