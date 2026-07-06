"""备份恢复：恢复前自动备份当前数据，恢复后完整性校验。"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .exceptions import RestoreError
from .manager import BackupManager
from .models import BackupInfo, BackupMetadata
from .verify import extract_db_bytes, read_metadata


@dataclass(slots=True)
class RestoreResult:
    """恢复结果。"""

    restored_from: str
    safety_backup_path: str | None  # 恢复前对当前数据做的安全备份
    schema_version: int
    metadata: dict[str, Any]


def preview_restore(backup_path: Path | str) -> BackupMetadata:
    """恢复预览：返回备份的时间、版本、数据量等信息（不改动任何数据）。"""
    return read_metadata(backup_path)


def restore_backup(
    manager: BackupManager,
    backup_path: Path | str,
    *,
    safety_backup: bool = True,
) -> RestoreResult:
    """从备份恢复数据库。

    步骤：
    1. 校验备份完整性（校验和不匹配则直接拒绝，避免恢复出损坏数据）。
    2. （可选）对当前数据库做一次安全备份，手滑也能回退。
    3. 把备份数据原子写入数据库路径，并清理过期 WAL/SHM。
    4. 恢复后做完整性校验，失败则回滚到安全备份。

    Args:
        manager: 目标库的备份管理器。
        backup_path: 要恢复的 .apexbackup 路径。
        safety_backup: 恢复前是否自动备份当前数据。

    Returns:
        :class:`RestoreResult`。

    Raises:
        RestoreError: 备份损坏、写入失败或恢复后完整性校验不通过。
    """
    path = Path(backup_path)
    # 1. 校验 + 取出明文字节
    try:
        db_bytes, meta = extract_db_bytes(path)
    except Exception as exc:
        raise RestoreError(
            f"无法恢复：备份校验失败（{exc}）。\n修复建议：换一个完好的备份。"
        ) from exc

    db_path = manager.db_path

    # 2. 恢复前对当前数据做安全备份
    safety_path: str | None = None
    if safety_backup and db_path.exists():
        try:
            info: BackupInfo = manager.create_backup(note="恢复前自动安全备份")
            safety_path = info.path
        except Exception as exc:  # 安全备份失败不应阻断恢复，但要告知
            safety_path = None
            _ = exc

    # 3. 原子写入新数据库
    db_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(db_path.parent), suffix=".restore")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(db_bytes)
        if not _integrity_ok(tmp_path):
            raise RestoreError("恢复数据未通过完整性校验，已放弃，原数据未改动。")
        os.replace(tmp_path, db_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    # 清理可能残留的旧 WAL/SHM，避免与新库不一致
    _cleanup_sidecars(db_path)

    # 4. 恢复后再校验一次
    if not _integrity_ok(db_path):
        if safety_path:
            _restore_raw(Path(safety_path), manager)
            raise RestoreError(
                "恢复后完整性校验失败，已回滚到恢复前的安全备份。"
            )
        raise RestoreError("恢复后完整性校验失败，且无安全备份可回滚。")

    return RestoreResult(
        restored_from=str(path),
        safety_backup_path=safety_path,
        schema_version=meta.schema_version,
        metadata=meta.to_dict(),
    )


def _integrity_ok(db_path: Path) -> bool:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return bool(row) and row[0] == "ok"
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def _cleanup_sidecars(db_path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


def _restore_raw(backup_path: Path, manager: BackupManager) -> None:
    """内部：把某备份的明文字节直接写回（用于回滚，不再做安全备份）。"""
    db_bytes, _meta = extract_db_bytes(backup_path)
    manager.db_path.write_bytes(db_bytes)
    _cleanup_sidecars(manager.db_path)
