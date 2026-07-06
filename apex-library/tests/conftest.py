"""apex-library 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()
