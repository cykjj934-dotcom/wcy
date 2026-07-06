"""解析校验与置信度测试。"""

from __future__ import annotations

from apex_parser import (
    ParseSource,
    QuestionDict,
    QuestionType,
    check_answer_parseable,
    compute_confidence,
    validate_question,
)


def test_check_answer_parseable_math() -> None:
    assert check_answer_parseable("2x") is True
    assert check_answer_parseable("x = 2") is True
    assert check_answer_parseable(r"\frac{1}{2}") is True


def test_check_answer_parseable_textual() -> None:
    # 文字型答案不强制解析
    assert check_answer_parseable("是无理数") is True


def test_check_answer_unparseable() -> None:
    assert check_answer_parseable(")(+*=") is False
    assert check_answer_parseable("") is False


def test_compute_confidence_complete() -> None:
    q = QuestionDict(
        content="求函数 f(x)=x^2 的导数", goal="求导", answer="2x",
        category="导数", question_type=QuestionType.SOLVE,
        knowledge_points=[],
    )
    from apex_parser.models import KnowledgeDict

    q.knowledge_points = [KnowledgeDict(name="导数运算")]
    conf = compute_confidence(q)
    assert conf >= 0.8


def test_compute_confidence_local_discounted() -> None:
    q = QuestionDict(content="题干内容", category="导数", source=ParseSource.LOCAL,
                     question_type=QuestionType.SOLVE)
    ai_q = QuestionDict(content="题干内容", category="导数", source=ParseSource.AI,
                        question_type=QuestionType.SOLVE)
    assert compute_confidence(q) < compute_confidence(ai_q)


def test_validate_flags_short_content() -> None:
    q = validate_question(QuestionDict(content="x"))
    assert any("题干" in i for i in q.issues)
    assert q.needs_review is True


def test_validate_unknown_category() -> None:
    q = validate_question(QuestionDict(content="一道完整的题目内容", category="玄学"))
    assert any("未知一级分类" in i for i in q.issues)


def test_validate_bad_answer() -> None:
    q = validate_question(
        QuestionDict(content="解方程 x-1=0", category="函数", answer=")(+*=")
    )
    assert any("无法解析" in i for i in q.issues)
    assert q.needs_review is True


def test_validate_clamps_difficulty() -> None:
    q = validate_question(QuestionDict(content="完整题干内容", difficulty=5.0))
    assert 0.0 <= q.difficulty <= 1.0


def test_validate_missing_category_suggests() -> None:
    q = validate_question(QuestionDict(content="求函数 f(x)=x^2 的导数"))
    assert any("缺少分类" in i for i in q.issues)
    # 应给出建议分类
    assert any("建议分类" in i for i in q.issues)


def test_validate_good_question_no_review() -> None:
    from apex_parser.models import KnowledgeDict

    q = validate_question(QuestionDict(
        content="求函数 f(x)=x^2 在 x=1 处的导数", goal="求导", answer="2",
        category="导数", question_type=QuestionType.SOLVE,
        knowledge_points=[KnowledgeDict(name="导数运算")],
    ))
    assert q.confidence >= 0.6
    assert q.needs_review is False
