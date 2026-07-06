"""apex-achievements 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import gamify


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def stats_db(db: Database) -> Database:
    """设置一组用户统计，便于成就检测。"""
    gamify.update_stats(
        db, total_questions=120, total_correct=110, current_streak=8,
        longest_streak=8,
    )
    gamify.add_xp(db, 1500)
    return db
