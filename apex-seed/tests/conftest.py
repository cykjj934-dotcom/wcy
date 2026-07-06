"""apex-seed 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate


@pytest.fixture()
def db() -> Iterator[Database]:
    """初始化好的内存数据库。"""
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()
