"""质量评估与自动打标签测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_classifier import (
    assess_quality,
    assess_quality_local,
    apply_tags,
    classify_local,
    extract_knowledge_local,
    extract_methods,
    generate_tags,
)
from apex_tags import TagManager


def test_quality_good_question() -> None:
    q = assess_quality_local("综合题", solution_count=3, knowledge_count=4, difficulty=0.7)
    assert q.is_good is True
    assert q.is_mother is True  # 3 解法
    assert q.quality_score >= 0.6


def test_quality_error_prone() -> None:
    q = assess_quality_local("这是易错题，注意定义域陷阱")
    assert q.is_error_prone is True
    assert q.is_trap is True


def test_quality_classic() -> None:
    q = assess_quality_local("2023高考真题压轴题")
    assert q.is_classic is True


def test_quality_simple() -> None:
    q = assess_quality_local("求 1+1", difficulty=0.1)
    assert q.is_good is False


def test_assess_quality_ai(ai_client) -> None:
    client = ai_client({"quality_score": 0.9, "is_good": True, "is_classic": True,
                        "is_error_prone": False, "is_mother": False, "is_trap": False,
                        "reasons": ["典型好题"]})
    q = assess_quality("题", client)
    assert q.quality_score == 0.9 and q.is_classic


def test_assess_quality_ai_fallback(ai_client) -> None:
    from apex_deepseek.exceptions import BudgetExceededError

    client = ai_client(BudgetExceededError("超支"))
    q = assess_quality("易错题注意陷阱", client)
    assert q.is_error_prone  # 本地兜底仍能评估


def test_extract_methods() -> None:
    methods = extract_methods("利用分离参数并数形结合，再构造函数")
    assert "分离参数" in methods
    assert "数形结合" in methods
    assert "构造法" in methods


def test_generate_tags() -> None:
    text = "易错的导数综合题"
    classification = classify_local(text)
    kps = extract_knowledge_local(text)
    methods = extract_methods(text)
    quality = assess_quality_local(text, knowledge_count=len(kps))
    tags = generate_tags(classification=classification, knowledge_points=kps,
                         methods=methods, quality=quality)
    kinds = {t.kind for t in tags}
    assert "knowledge" in kinds or "quality" in kinds
    # 易错题质量标签
    assert any(t.name == "易错题" for t in tags)


def test_generate_tags_dedup() -> None:
    from apex_classifier.models import KnowledgePoint

    tags = generate_tags(
        knowledge_points=[KnowledgePoint("导数运算"), KnowledgePoint("导数运算")],
    )
    names = [t.name for t in tags]
    assert names.count("导数运算") == 1


def test_apply_tags(db: Database) -> None:
    q = questions_crud.create(db, Question(content="导数易错题", answer=""))
    text = "导数易错题，注意定义域"
    tags = generate_tags(
        knowledge_points=extract_knowledge_local(text),
        quality=assess_quality_local(text),
    )
    applied = apply_tags(db, q, tags, min_confidence=0.5)
    assert applied  # 至少应用了一些标签
    # 题目确实被打了标签
    mgr = TagManager(db)
    assert len(mgr.get_question_tags(q)) == len(applied)


def test_apply_tags_respects_confidence(db: Database) -> None:
    from apex_classifier.models import TagSuggestion

    q = questions_crud.create(db, Question(content="题", answer=""))
    tags = [TagSuggestion("低置信", 0.3, "method"), TagSuggestion("高置信", 0.9, "method")]
    applied = apply_tags(db, q, tags, min_confidence=0.5)
    mgr = TagManager(db)
    names = {t.name for t in mgr.get_question_tags(q)}
    assert "高置信" in names
    assert "低置信" not in names
