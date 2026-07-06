"""apex-mistakes 测试公共夹具。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable, Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, Question


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def attempt(db: Database) -> Callable[..., None]:
    """便捷写入一次作答。"""

    def _add(qid: int, correct: bool, *, when: datetime | None = None,
             mistake_type: str | None = None) -> None:
        attempts_crud.create(db, Attempt(
            question_id=qid, is_correct=correct, mistake_type=mistake_type,
            created_at=(when or datetime.now()).isoformat(timespec="seconds"),
        ))

    return _add


@pytest.fixture()
def mistakes_db(db: Database, attempt) -> Database:
    """构造错题场景：
    q1 高频概念错（错 3 次），q2 计算错错 1 次后连对 5 次（已掌握），q3 错 1 次。
    """
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    q1 = questions_crud.create(db, Question(content="导数难题", answer="", category="导数"))
    q2 = questions_crud.create(db, Question(content="导数易题", answer="", category="导数"))
    q3 = questions_crud.create(db, Question(content="三角题", answer="", category="三角函数"))
    for q in (q1, q2, q3):
        knowledge_crud.link_question(db, q, k) if q != q3 else None

    base = datetime(2026, 6, 1, 12, 0)
    # q1: 错 3 次（高频，概念错）
    for i in range(3):
        attempt(q1, False, when=base + timedelta(days=i), mistake_type="概念错")
    # q2: 错 1 次（计算错），之后连对 5 次（完全掌握）
    attempt(q2, False, when=base, mistake_type="计算错")
    for i in range(5):
        attempt(q2, True, when=base + timedelta(days=i + 1))
    # q3: 错 1 次（审题错）
    attempt(q3, False, when=base, mistake_type="审题错")

    db._ids = {"q1": q1, "q2": q2, "q3": q3, "k": k}  # type: ignore[attr-defined]
    db._base = base  # type: ignore[attr-defined]
    return db
