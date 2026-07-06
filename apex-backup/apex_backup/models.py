"""apex-backup 数据模型与常量。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# .apexbackup 容器内的成员名
DB_MEMBER = "data.db"
DB_MEMBER_ENC = "data.db.enc"
META_MEMBER = "metadata.json"

# 备份格式版本
FORMAT_VERSION = 1
BACKUP_SUFFIX = ".apexbackup"


@dataclass(slots=True)
class BackupMetadata:
    """备份元数据（写入 .apexbackup 内的 metadata.json）。"""

    created_at: str
    schema_version: int
    checksum_sha256: str  # 数据库明文字节的 SHA256（加密前计算）
    encrypted: bool = False
    note: str = ""
    format_version: int = FORMAT_VERSION
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "apexbackup",
            "format_version": self.format_version,
            "created_at": self.created_at,
            "schema_version": self.schema_version,
            "checksum_sha256": self.checksum_sha256,
            "encrypted": self.encrypted,
            "note": self.note,
            "stats": self.stats,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BackupMetadata":
        return cls(
            created_at=data["created_at"],
            schema_version=int(data.get("schema_version", 0)),
            checksum_sha256=data["checksum_sha256"],
            encrypted=bool(data.get("encrypted", False)),
            note=data.get("note", ""),
            format_version=int(data.get("format_version", FORMAT_VERSION)),
            stats=data.get("stats", {}),
        )


@dataclass(slots=True)
class BackupInfo:
    """一个备份文件的概要信息（用于列表展示）。"""

    path: str
    filename: str
    created_at: str
    size_bytes: int
    schema_version: int
    encrypted: bool
    note: str
    checksum_sha256: str
    stats: dict[str, Any] = field(default_factory=dict)
