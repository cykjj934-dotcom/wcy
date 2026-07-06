"""数据库修复工具。

当 ``PRAGMA integrity_check`` 报告损坏时，尝试把仍可读取的数据迁移到一个
全新的、结构完整的数据库中，从而最大限度抢救数据。修复前会把损坏文件
另存为 ``*.corrupt-<时间戳>``，绝不直接覆盖。
"""

from __future__ import annotations

import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from .database import SCHEMA_STATEMENTS, Database
from .exceptions import RepairError
from .indexes import INDEX_STATEMENTS


@dataclass(slots=True)
class RepairReport:
    """修复结果报告。"""

    healthy: bool  # 修复前是否本就健康
    repaired: bool  # 是否实际执行了重建
    recovered_rows: int = 0  # 抢救出的行数
    dropped_tables: list[str] = field(default_factory=list)  # 完全无法读取的表
    corrupt_backup: str | None = None  # 损坏文件的备份路径


def _table_names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return [r[0] for r in rows]


def repair_database(db_path: Path | str) -> RepairReport:
    """检查并（在必要时）修复数据库。

    Args:
        db_path: 数据库文件路径。

    Returns:
        :class:`RepairReport`，描述是否健康、是否重建、抢救了多少数据。

    Raises:
        RepairError: 文件不存在，或重建后的库仍无法通过完整性校验。
    """
    path = Path(db_path)
    if not path.exists():
        raise RepairError(f"数据库不存在：{path}。修复建议：确认路径或从备份恢复。")

    # 先判断是否健康。
    probe = Database(path, wal_mode=False, auto_vacuum=False)
    try:
        if probe.integrity_check():
            return RepairReport(healthy=True, repaired=False)
    finally:
        probe.close()

    # ---- 不健康：重建 ----
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    rebuilt_path = path.with_suffix(path.suffix + f".rebuilt-{timestamp}")
    report = RepairReport(healthy=False, repaired=True)

    target = Database(rebuilt_path, wal_mode=False, auto_vacuum=False)
    target.initialize()

    src = sqlite3.connect(str(path))
    src.row_factory = sqlite3.Row
    try:
        for table in target.table_names():
            try:
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.DatabaseError:
                report.dropped_tables.append(table)
                continue
            report.recovered_rows += _copy_rows(target, table, rows)
    finally:
        src.close()

    target.ensure_integrity()  # 重建库必须健康，否则抛 IntegrityCheckError
    target.close()

    # 备份损坏文件，再用重建库替换原文件。
    corrupt_backup = path.with_suffix(path.suffix + f".corrupt-{timestamp}")
    shutil.move(str(path), str(corrupt_backup))
    shutil.move(str(rebuilt_path), str(path))
    _cleanup_wal(path)
    report.corrupt_backup = str(corrupt_backup)
    return report


def _copy_rows(target: Database, table: str, rows: list[sqlite3.Row]) -> int:
    """把抢救出的行批量写入目标库，逐行容错。"""
    copied = 0
    for row in rows:
        keys = row.keys()
        placeholders = ", ".join("?" for _ in keys)
        columns = ", ".join(keys)
        sql = f"INSERT OR IGNORE INTO {table} ({columns}) VALUES ({placeholders})"
        try:
            with target.transaction() as conn:
                conn.execute(sql, tuple(row[k] for k in keys))
            copied += 1
        except sqlite3.Error:
            continue  # 跳过无法写入的脏行
    return copied


def _cleanup_wal(path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


def rebuild_indexes(db: Database) -> None:
    """重建所有索引（索引损坏或迁移后调用）。"""
    with db.transaction() as conn:
        for stmt in INDEX_STATEMENTS:
            conn.execute(stmt)


__all__ = ["RepairReport", "repair_database", "rebuild_indexes", "SCHEMA_STATEMENTS"]
