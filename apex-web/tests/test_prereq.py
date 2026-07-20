"""学习路径（prereq）掌握度口径与 apex-graph 统一的回归测试。

历史 bug：学习路径用 attempts 正确率、知识图谱用 FSRS 可提取性，
同一模块在两个 Tab 状态矛盾。统一后模块掌握度 = 其下知识点掌握度
（FSRS 口径）按题目数加权平均，attempts 正确率仅作无知识点数据时的兜底。
"""

from __future__ import annotations

import pytest

from apex_db import Database, migrate
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.models import Attempt, KnowledgeTag, Question

from apex_graph import build_knowledge_graph, knowledge_mastery
from apex_web.core.prereq import prerequisite_map


@pytest.fixture()
def db() -> Database:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


def _seed_function_module(db: Database) -> dict[str, int]:
    k1 = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    k2 = knowledge_crud.create(db, KnowledgeTag(name="单调性", category="导数"))
    q1 = questions_crud.create(db, Question(content="求导 A", answer="", category="导数"))
    q2 = questions_crud.create(db, Question(content="求导 B", answer="", category="导数"))
    knowledge_crud.link_question(db, q1, k1)
    knowledge_crud.link_question(db, q2, k2)
    # FSRS 可提取性：q1 掌握好，q2 薄弱
    for qid, r in ((q1, 0.9), (q2, 0.3)):
        db.execute(
            "INSERT INTO memory_states "
            "(question_id, stability, difficulty, retrievability, repetitions, lapses, is_due) "
            "VALUES (?, 1.0, 0.5, ?, 1, 0, 0)",
            (qid, r),
        )
    # 题目数权重：k1=2, k2=1
    db.execute("UPDATE knowledge_tags SET question_count=? WHERE id=?", (2, k1))
    db.execute("UPDATE knowledge_tags SET question_count=? WHERE id=?", (1, k2))
    return {"k1": k1, "k2": k2, "q1": q1, "q2": q2}


def test_module_mastery_weighted_from_knowledge(db: Database) -> None:
    ids = _seed_function_module(db)
    data = prerequisite_map(db)
    func = next(n for n in data["nodes"] if n["key"] == "function")
    # (0.9*2 + 0.3*1) / 3 = 0.7，与图谱知识点同口径
    assert func["mastery"] == pytest.approx(0.7, abs=1e-3)
    assert func["accuracy"] == func["mastery"]  # 兼容字段数值一致
    assert knowledge_mastery(db, ids["k1"]) == 0.9
    g = build_knowledge_graph(db)
    assert g.get_node(f"k{ids['k1']}").mastery == 0.9


def test_status_follows_fsrs_not_attempt_accuracy(db: Database) -> None:
    ids = _seed_function_module(db)
    # attempts 正确率故意做得很低（1/6 ≈ 0.17），FSRS 掌握度 0.7
    for _ in range(5):
        attempts_crud.create(db, Attempt(question_id=ids["q2"], is_correct=False))
    attempts_crud.create(db, Attempt(question_id=ids["q1"], is_correct=True))
    data = prerequisite_map(db)
    func = next(n for n in data["nodes"] if n["key"] == "function")
    # 若仍走 attempts 口径会是 weak（0.17 < 0.6）；统一后应为 ok（0.7）
    assert func["status"] == "ok"


def test_fallback_to_attempts_when_no_knowledge_tags(db: Database) -> None:
    q = questions_crud.create(db, Question(content="三角化简", answer="", category="三角函数"))
    for _ in range(3):
        attempts_crud.create(db, Attempt(question_id=q, is_correct=True))
    for _ in range(3):
        attempts_crud.create(db, Attempt(question_id=q, is_correct=False))
    data = prerequisite_map(db)
    trig = next(n for n in data["nodes"] if n["key"] == "trig")
    # 无知识点关联 → 回退 attempts 正确率 0.5 → weak
    assert trig["mastery"] == pytest.approx(0.5, abs=1e-3)
    assert trig["status"] == "weak"
