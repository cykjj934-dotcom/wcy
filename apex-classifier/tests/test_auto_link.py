"""自动关联发现与批量归类测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import KnowledgeTag, Question, Solution
from apex_classifier import auto_classify_one, auto_link, batch_classify, discover_links
from apex_links import LinkManager


def _seed(db: Database) -> dict[str, int]:
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    q1 = questions_crud.create(db, Question(content="求 x^2 导数", answer="", category="导数",
                                            difficulty=0.3))
    q2 = questions_crud.create(db, Question(content="求 x^3 导数", answer="", category="导数",
                                            difficulty=0.4))
    for q in (q1, q2):
        knowledge_crud.link_question(db, q, k)
        solutions_crud.create(db, Solution(question_id=q, method_name="求导法则",
                                           method_category="导数", content="..."))
    return {"q1": q1, "q2": q2, "k": k}


def test_discover_links(db: Database) -> None:
    ids = _seed(db)
    suggestions = discover_links(db, ids["q1"])
    assert any(s.to_question_id == ids["q2"] for s in suggestions)


def test_auto_link(db: Database) -> None:
    ids = _seed(db)
    created = auto_link(db, ids["q1"], min_strength=0.3)
    assert created  # 建立了链接
    mgr = LinkManager(db)
    assert mgr.degree(ids["q1"]) >= 1


def test_auto_classify_one() -> None:
    r = auto_classify_one("求函数 f(x)=x^3 的导数并讨论单调性")
    assert r.classification.category == "导数"
    assert r.knowledge_points  # 提取了知识点
    assert r.quality is not None
    assert isinstance(r.tags, list)


def test_auto_classify_with_methods() -> None:
    r = auto_classify_one("用分离参数求含参导数恒成立问题")
    assert "分离参数" in r.methods


def test_batch_classify_basic(db: Database) -> None:
    q1 = questions_crud.create(db, Question(content="求 f(x)=x^3 的导数", answer=""))
    q2 = questions_crud.create(db, Question(content="化简 sin2x 三角函数", answer=""))
    progress: list[int] = []
    items = batch_classify(db, progress_callback=lambda p, t: progress.append(p))
    assert len(items) == 2
    assert progress and progress[-1] == 100
    cats = {it.question_id: it.result.classification.category for it in items}
    assert cats[q1] == "导数"
    assert cats[q2] == "三角函数"


def test_batch_only_unclassified(db: Database) -> None:
    # q1 已分类，q2 未分类
    questions_crud.create(db, Question(content="已分类题", answer="", category="导数"))
    q2 = questions_crud.create(db, Question(content="求导数 f(x)=x^3", answer=""))
    items = batch_classify(db, only_unclassified=True)
    # 只处理未分类的 q2
    assert len(items) == 1
    assert items[0].question_id == q2


def test_batch_apply_writes_back(db: Database) -> None:
    q = questions_crud.create(db, Question(content="求函数 f(x)=x^3 的导数并讨论单调性", answer=""))
    items = batch_classify(db, apply=True)
    assert items[0].applied is True
    updated = questions_crud.require(db, q)
    assert updated.category == "导数"  # 已写回


def test_batch_specific_ids(db: Database) -> None:
    q1 = questions_crud.create(db, Question(content="求导数", answer=""))
    questions_crud.create(db, Question(content="另一题", answer=""))
    items = batch_classify(db, question_ids=[q1])
    assert len(items) == 1
    assert items[0].question_id == q1


def test_batch_with_ai(db: Database, ai_client) -> None:
    questions_crud.create(db, Question(content="某题", answer=""))
    client = ai_client(
        {"category": "解析几何", "confidence": 0.95},  # classify
        [{"name": "椭圆的标准方程", "importance": 0.9, "role": "核心考点"}],  # knowledge
    )
    items = batch_classify(db, client=client)
    assert items[0].result.classification.category == "解析几何"
