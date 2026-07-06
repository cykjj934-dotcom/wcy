"""apex-fsrs 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import KnowledgeTag, Question


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def qdb(db: Database) -> Database:
    """含若干题目与知识点的数据库。"""
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    ids = []
    for i in range(3):
        qid = questions_crud.create(db, Question(content=f"导数题{i}", answer="",
                                                 category="导数", difficulty=0.4 + i * 0.1))
        knowledge_crud.link_question(db, qid, k)
        ids.append(qid)
    db._ids = ids  # type: ignore[attr-defined]
    db._kid = k  # type: ignore[attr-defined]
    return db
