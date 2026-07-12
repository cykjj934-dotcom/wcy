"""apex-graph 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from datetime import datetime, timezone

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
def graph_db(db: Database) -> Database:
    """一个有题目、知识点、作答、链接的数据库。

    结构：q1-q2-q3 互链（导数簇），q4 孤立（三角，无链接）。
    """
    k_d = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    k_m = knowledge_crud.create(db, KnowledgeTag(name="单调性", category="导数", parent_id=k_d))
    k_t = knowledge_crud.create(db, KnowledgeTag(name="三角恒等", category="三角函数"))

    q1 = questions_crud.create(db, Question(content="求导数 A", answer="", category="导数",
                                            difficulty=0.3, quality_score=0.8))
    q2 = questions_crud.create(db, Question(content="求导数 B", answer="", category="导数",
                                            difficulty=0.5, quality_score=0.6))
    q3 = questions_crud.create(db, Question(content="导数压轴 C", answer="", category="导数",
                                            difficulty=0.9, quality_score=0.9))
    q4 = questions_crud.create(db, Question(content="三角化简 D", answer="", category="三角函数",
                                            difficulty=0.5))
    for q, k in ((q1, k_d), (q2, k_d), (q2, k_m), (q3, k_m), (q4, k_t)):
        knowledge_crud.link_question(db, q, k)

    # 作答记录 -> 掌握度（q1 掌握好，q3 薄弱）
    questions_crud.record_review(db, q1, correct=True)
    questions_crud.record_review(db, q1, correct=True)
    questions_crud.record_review(db, q3, correct=False)
    attempts_crud.create(db, Attempt(question_id=q1, is_correct=True))

    _now = datetime.now(timezone.utc).isoformat()
    for _f, _t, _type, _str in [
        (q1, q2, "同考点", 0.7),
        (q2, q3, "进阶", 0.6),
        (q1, q3, "进阶", 0.5),
    ]:
        db.execute(
            "INSERT INTO links (from_question_id, to_question_id, link_type, strength, created_at, is_auto) "
            "VALUES (?, ?, ?, ?, ?, 0)",
            (_f, _t, _type, _str, _now),
        )

    db._ids = {"q1": q1, "q2": q2, "q3": q3, "q4": q4,  # type: ignore[attr-defined]
               "k_d": k_d, "k_m": k_m, "k_t": k_t}
    return db
