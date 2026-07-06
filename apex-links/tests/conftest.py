"""apex-links 测试公共夹具。"""

from __future__ import annotations

from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import KnowledgeTag, Question, Solution


@pytest.fixture()
def db() -> Iterator[Database]:
    """初始化好的内存数据库。"""
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def seeded_db(db: Database) -> Database:
    """填充一批题目、知识点、解法的数据库，用于强度/推荐测试。"""
    # 知识点
    k_deriv = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    k_mono = knowledge_crud.create(db, KnowledgeTag(name="导数与单调性", category="导数"))
    k_tri = knowledge_crud.create(db, KnowledgeTag(name="三角恒等变换", category="三角函数"))

    # 题目 1：导数，简单
    q1 = questions_crud.create(db, Question(content="求 x^2 的导数", answer="2x",
                                            category="导数", difficulty=0.3))
    knowledge_crud.link_question(db, q1, k_deriv)
    solutions_crud.create(db, Solution(question_id=q1, method_name="求导法则",
                                       method_category="导数", content="..."))

    # 题目 2：导数，中等（与 1 同考点、同解法、难度接近）
    q2 = questions_crud.create(db, Question(content="求 x^3 的导数并讨论单调性", answer="3x^2",
                                            category="导数", difficulty=0.5))
    knowledge_crud.link_question(db, q2, k_deriv)
    knowledge_crud.link_question(db, q2, k_mono)
    solutions_crud.create(db, Solution(question_id=q2, method_name="求导法则",
                                       method_category="导数", content="..."))

    # 题目 3：导数，困难（进阶题）
    q3 = questions_crud.create(db, Question(content="含参导数恒成立问题", answer="a<=0",
                                            category="导数", difficulty=0.9))
    knowledge_crud.link_question(db, q3, k_mono)

    # 题目 4：三角函数（不同分类，弱关联）
    q4 = questions_crud.create(db, Question(content="化简 sin2x", answer="2sinxcosx",
                                            category="三角函数", difficulty=0.5))
    knowledge_crud.link_question(db, q4, k_tri)

    db._ids = {"q1": q1, "q2": q2, "q3": q3, "q4": q4}  # type: ignore[attr-defined]
    return db
