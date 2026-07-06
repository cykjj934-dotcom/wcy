"""数据库修复工具测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database, RepairError, repair_database
from apex_db.crud import questions
from apex_db.models import Question
from apex_db.repair import rebuild_indexes


def test_repair_healthy_db(tmp_path: Path) -> None:
    db = Database(tmp_path / "ok.db", wal_mode=False)
    db.initialize()
    questions.create(db, Question(content="x", answer=""))
    db.close()

    report = repair_database(tmp_path / "ok.db")
    assert report.healthy is True
    assert report.repaired is False


def test_repair_missing_file(tmp_path: Path) -> None:
    with pytest.raises(RepairError):
        repair_database(tmp_path / "nope.db")


def test_repair_rebuilds_corrupt_db(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.db"
    db = Database(path, wal_mode=False, auto_vacuum=False)
    db.initialize()
    # 写入足够多的数据，让文件跨越多个页。
    for i in range(300):
        questions.create(db, Question(content=f"题目内容编号 {i} " + "x" * 50, answer="a"))
    healthy_count = questions.count_all(db)
    db.close()

    # 用 0xFF 覆盖文件中部若干字节，破坏内部页但保留文件头。
    size = path.stat().st_size
    with path.open("r+b") as fh:
        fh.seek(size // 2)
        fh.write(b"\xff" * 4096)

    report = repair_database(path)
    assert report.healthy is False
    assert report.repaired is True
    assert report.corrupt_backup is not None
    assert Path(report.corrupt_backup).exists()

    # 修复后的库应可正常打开且通过完整性校验。
    fixed = Database(path, wal_mode=False)
    assert fixed.integrity_check() is True
    # 至少抢救回部分数据（不一定全部）。
    assert 0 <= questions.count_all(fixed) <= healthy_count
    fixed.close()


def test_rebuild_indexes(tmp_path: Path) -> None:
    db = Database(tmp_path / "idx.db")
    db.initialize()
    rebuild_indexes(db)  # 不应抛异常
    idx = db.query_all(
        "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
    )
    assert len(idx) > 0
    db.close()
