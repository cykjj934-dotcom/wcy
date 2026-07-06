"""apex-review-scheduler 测试公共夹具。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, Question
from apex_fsrs import Rating, ReviewScheduler


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def study_db(db: Database):
    """含已复习题（部分到期）+ 新题 + 错题的数据库。"""
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    kt = knowledge_crud.create(db, KnowledgeTag(name="三角恒等", category="三角函数"))

    reviewed, new, wrong = [], [], []
    now = datetime(2026, 1, 1, 12, 0, 0)
    sched = ReviewScheduler(db)

    # 3 道已复习（很久以前，现在已到期）
    for i in range(3):
        qid = questions_crud.create(db, Question(content=f"复习题{i}", answer="",
                                                 category="导数", difficulty=0.5))
        knowledge_crud.link_question(db, qid, k)
        sched.schedule_review(qid, Rating.GOOD, now=now - timedelta(days=100))
        reviewed.append(qid)

    # 2 道新题（从未复习）
    for i in range(2):
        qid = questions_crud.create(db, Question(content=f"新题{i}", answer="",
                                                 category="三角函数", difficulty=0.4))
        knowledge_crud.link_question(db, qid, kt)
        new.append(qid)

    # 1 道错题
    wq = questions_crud.create(db, Question(content="错题", answer="", category="导数"))
    attempts_crud.create(db, Attempt(question_id=wq, is_correct=False))
    wrong.append(wq)

    db._now = now  # type: ignore[attr-defined]
    db._reviewed = reviewed  # type: ignore[attr-defined]
    db._new = new  # type: ignore[attr-defined]
    db._wrong = wrong  # type: ignore[attr-defined]
    db._kid = k  # type: ignore[attr-defined]
    return db
