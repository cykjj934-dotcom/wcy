"""补充覆盖各 CRUD 模块的简单读取/删除路径。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import attempts, knowledge, questions, reviews, solutions
from apex_db.models import (
    Attempt,
    KnowledgeTag,
    Question,
    Review,
    Solution,
)


def test_attempts_get_delete_list_recent(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    aid = attempts.create(db, Attempt(question_id=qid, is_correct=True))
    assert attempts.get(db, aid).is_correct is True
    assert len(attempts.list_for_question(db, qid, limit=10)) == 1
    assert len(attempts.recent(db, limit=5)) == 1
    assert attempts.accuracy_for_question(db, 999) == 0.0  # 无记录
    assert attempts.delete(db, aid)
    assert attempts.get(db, aid) is None


def test_knowledge_get_update_delete_find(db: Database) -> None:
    kid = knowledge.create(db, KnowledgeTag(name="三角函数", category="三角"))
    assert knowledge.get(db, kid).name == "三角函数"
    assert knowledge.update(db, kid, importance=0.95)
    assert knowledge.find_by_name(db, "三角函数").id == kid
    assert knowledge.find_by_name(db, "不存在") is None
    assert len(knowledge.list_by_category(db, "三角")) == 1

    qid = questions.create(db, Question(content="x", answer=""))
    knowledge.link_question(db, qid, kid)
    assert knowledge.questions_for_knowledge(db, kid) == [qid]
    assert knowledge.delete(db, kid)


def test_solutions_get_update_delete(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    sid = solutions.create(db, Solution(question_id=qid, method_name="m", content="c"))
    assert solutions.get(db, sid).method_name == "m"
    assert solutions.update(db, sid, notes="适用于压轴题")
    assert solutions.get(db, sid).notes == "适用于压轴题"
    assert solutions.delete(db, sid)
    assert solutions.get(db, sid) is None
    assert solutions.get_optimal(db, qid) is None  # 无最优解


def test_reviews_get_update_delete_and_config(db: Database) -> None:
    rid = reviews.create(
        db, Review(review_type="monthly", period_start="2026-06-01", period_end="2026-06-30")
    )
    assert reviews.get(db, rid).review_type == "monthly"
    assert reviews.update(db, rid, title="六月总结")
    assert reviews.get(db, rid).title == "六月总结"
    assert reviews.delete(db, rid)
    assert reviews.get(db, rid) is None

    reviews.set_config(db, "a", "1")
    reviews.set_config(db, "b", "2")
    assert reviews.all_config(db) == {"a": "1", "b": "2"}


def test_reviews_total_cost_since(db: Database) -> None:
    reviews.record_api_usage(db, "2026-06-01", "m", cost=0.01)
    reviews.record_api_usage(db, "2026-06-20", "m", cost=0.02)
    assert reviews.total_cost(db, since="2026-06-10") == 0.02
