"""apex-tags 测试公共夹具。"""

from __future__ import annotations

from datetime import datetime
from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import memory as memory_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, MemoryState, Question


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def data_db(db: Database) -> Database:
    """含题目、知识点、作答、记忆状态的数据库，用于智能标签测试。"""
    k_hot = knowledge_crud.create(db, KnowledgeTag(name="导数应用", category="导数"))
    k_cold = knowledge_crud.create(db, KnowledgeTag(name="集合", category="集合与逻辑"))

    # q1：高频知识点、做错过、即将遗忘、薄弱
    q1 = questions_crud.create(db, Question(content="导数题1", answer="", category="导数",
                                            difficulty=0.6))
    # q2：高频知识点、掌握好
    q2 = questions_crud.create(db, Question(content="导数题2", answer="", category="导数",
                                            difficulty=0.4))
    # q3：冷门知识点
    q3 = questions_crud.create(db, Question(content="集合题", answer="", category="集合与逻辑",
                                            difficulty=0.2))
    for q in (q1, q2):
        knowledge_crud.link_question(db, q, k_hot)
    knowledge_crud.link_question(db, q3, k_cold)

    # 掌握度：q1 差（0/2），q2 好（2/2）
    questions_crud.record_review(db, q1, correct=False)
    questions_crud.record_review(db, q1, correct=False)
    questions_crud.record_review(db, q2, correct=True)
    questions_crud.record_review(db, q2, correct=True)

    # q1 最近做错
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=False,
                                     created_at=datetime.now().isoformat(timespec="seconds")))
    # q1 即将遗忘（next_review 在过去）
    memory_crud.upsert(db, MemoryState(question_id=q1, next_review="2020-01-01T00:00:00",
                                       is_due=True))

    db._ids = {"q1": q1, "q2": q2, "q3": q3, "k_hot": k_hot, "k_cold": k_cold}  # type: ignore[attr-defined]
    return db
