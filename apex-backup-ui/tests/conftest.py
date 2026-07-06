"""apex-backup-ui 测试公共夹具。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import questions as questions_crud
from apex_db.models import Question

from apex_backup_ui import BackupUIManager


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "knowledge.db"


@pytest.fixture()
def db(db_path: Path) -> Iterator[Database]:
    database = Database(db_path)
    database.initialize()
    migrate(database)
    questions_crud.create(database, Question(content="题1", answer="a", category="函数"))
    questions_crud.create(database, Question(content="题2", answer="b", category="函数"))
    yield database
    database.close()


@pytest.fixture()
def ui_manager(db: Database, db_path: Path, tmp_path: Path) -> BackupUIManager:
    return BackupUIManager(db, db_path, backup_dir=tmp_path / "backups")
