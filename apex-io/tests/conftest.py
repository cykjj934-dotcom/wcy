"""apex-io 测试公共夹具。"""

from __future__ import annotations

from typing import Any, Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Attempt, KnowledgeTag, Question, Solution


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def fresh_db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def io_db(db: Database) -> Database:
    """含 2 道题（1 好题带解法/知识点/错题）的数据库。"""
    k = knowledge_crud.create(db, KnowledgeTag(name="定义域", category="函数"))
    q1 = questions_crud.create(db, Question(
        content="求 y=log2(x^2-1) 定义域", answer="(-inf,-1)U(1,inf)", category="函数",
        sub_category="定义域", difficulty=0.5, is_premium=True, quality_score=0.9))
    q2 = questions_crud.create(db, Question(
        content="二次函数最值", answer="1", category="函数", difficulty=0.7))
    solutions_crud.create(db, Solution(question_id=q1, method_name="换元法", content="设 t=x^2-1",
                                       method_type="通用解", is_optimal=True))
    knowledge_crud.link_question(db, knowledge_id=k, question_id=q1)
    attempts_crud.create(db, Attempt(question_id=q2, is_correct=False, mistake_type="计算错误"))
    db._ids = {"k": k, "q1": q1, "q2": q2}  # type: ignore[attr-defined]
    return db


@pytest.fixture()
def sample_questions() -> list[dict[str, Any]]:
    """已序列化的题目 dict 列表（用于格式与导入测试）。"""
    return [
        {"content": "求 y=log2(x^2-1) 定义域", "answer": "(-inf,-1)U(1,inf)", "category": "函数",
         "sub_category": "定义域", "difficulty": 0.5, "source": "imported", "is_premium": True,
         "solutions": [{"method_name": "换元法", "content": "设 t=x^2-1"}],
         "knowledge": [{"name": "定义域", "category": "函数"}]},
        {"content": "二次函数最值", "answer": "1", "category": "函数", "difficulty": 0.7,
         "source": "imported"},
    ]


@pytest.fixture()
def job_manager(db: Database) -> Iterator[Any]:
    from apex_jobqueue import JobManager, set_default_manager

    manager = JobManager(db_path=":memory:", max_workers=2)
    set_default_manager(manager)
    yield manager
    manager.shutdown(wait=True)
    set_default_manager(JobManager(db_path=":memory:", max_workers=1))
