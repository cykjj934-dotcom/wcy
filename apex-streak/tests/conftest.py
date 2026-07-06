"""apex-streak 测试公共夹具。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import gamify
from apex_db.models import DailyRecord


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def add_day(db: Database) -> Callable[..., None]:
    """便捷写入某天的学习记录。"""

    def _add(d: date, *, questions: int = 5, xp: int = 50) -> None:
        gamify.upsert_daily(db, DailyRecord(
            date=d.isoformat(), questions_done=questions, xp_earned=xp
        ))

    return _add
