"""apex-backup 测试公共夹具。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from apex_backup import BackupManager
from apex_db import Database, migrate
from apex_db.crud import questions
from apex_db.models import Question


@pytest.fixture()
def populated_db(tmp_path: Path) -> Path:
    """创建一个带数据的数据库文件，返回其路径。"""
    db_path = tmp_path / "knowledge.db"
    db = Database(db_path, wal_mode=False)
    db.initialize()
    migrate(db)
    for i in range(20):
        questions.create(db, Question(content=f"题目 {i}", answer=f"答案 {i}", category="函数"))
    db.close()
    return db_path


@pytest.fixture()
def manager(populated_db: Path, tmp_path: Path) -> Iterator[BackupManager]:
    """基于已填充数据库的备份管理器。"""
    mgr = BackupManager(
        populated_db,
        backup_dir=tmp_path / "backups",
        keep_days=30,
        keep_count=10,
    )
    yield mgr
