"""apex-mindmap 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, Question

IN_MONTH_TS = "2026-06-10T10:00:00"


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def map_db(db: Database) -> Database:
    """含两类、知识点层级、题目、好题与本月错题的数据库。"""
    k_fn = knowledge_crud.create(db, KnowledgeTag(name="函数概念", category="函数"))
    k_log = knowledge_crud.create(db, KnowledgeTag(name="对数函数", category="函数", parent_id=k_fn))
    q1 = questions_crud.create(db, Question(content="求 y=log2(x^2-1) 定义域", answer="",
                                            category="函数", difficulty=0.4, is_premium=True,
                                            created_at=IN_MONTH_TS))
    q2 = questions_crud.create(db, Question(content="二次函数最值", answer="",
                                            category="函数", difficulty=0.6))
    q3 = questions_crud.create(db, Question(content="三角恒等变换", answer="",
                                            category="三角函数", difficulty=0.5))
    for q in (q1, q2):
        knowledge_crud.link_question(db, knowledge_id=k_log, question_id=q)
    knowledge_crud.link_question(db, knowledge_id=k_fn, question_id=q3)
    # 本月错题。
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=False, mistake_type="概念错误",
                                     created_at=IN_MONTH_TS))
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=False, mistake_type="概念错误",
                                     created_at=IN_MONTH_TS))
    attempts_crud.create(db, Attempt(question_id=q3, is_correct=False, mistake_type="计算错误",
                                     created_at=IN_MONTH_TS))
    db._ids = {"k_fn": k_fn, "k_log": k_log, "q1": q1, "q2": q2, "q3": q3}  # type: ignore[attr-defined]
    return db
