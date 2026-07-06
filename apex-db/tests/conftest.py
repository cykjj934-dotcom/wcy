"""apex-db 测试公共夹具。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from apex_db import Database, migrate


@pytest.fixture()
def db(tmp_path: Path) -> Iterator[Database]:
    """提供一个初始化好的临时文件数据库。"""
    database = Database(tmp_path / "test.db")
    database.initialize()
    migrate(database)
    yield database
    database.close()
