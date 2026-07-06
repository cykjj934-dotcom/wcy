"""解析结果校验与置信度评估。

用 apex-math 对答案做可解析性/数学合法性校验，结合结构完整性给出置信度。
低质量解析会被标记 ``needs_review=True``。
"""

from __future__ import annotations

import re

from apex_math import ParseError, classify, parse_expression

from .models import ParseSource, QuestionDict, QuestionType

# 已知一级分类。
_KNOWN_CATEGORIES = {
    "函数", "三角函数", "数列", "不等式", "立体几何", "解析几何",
    "概率统计", "导数", "向量", "集合与逻辑",
}
# 判断答案是否"看起来像数学表达式"的特征。
_MATH_HINT = re.compile(r"[0-9=+\-*/^√∫πxyz]|\\frac|\\sqrt|sin|cos|tan|log")
# 低于此置信度标记待人工确认。
_REVIEW_THRESHOLD = 0.6


def check_answer_parseable(answer: str) -> bool:
    """校验答案是否可被 SymPy 解析为合法数学对象。

    对非数学型答案（如证明结论文字）返回 True（不强制解析）。

    Args:
        answer: 答案文本。

    Returns:
        是否通过（可解析或非数学型）。
    """
    answer = (answer or "").strip()
    if not answer:
        return False
    # 取第一段（可能是 "x=2 或 x=3"）尝试解析。
    candidate = re.split(r"[或,，;；]", answer)[0].strip()
    if not _MATH_HINT.search(candidate):
        return True  # 文字型答案不强制解析
    try:
        if "=" in candidate:
            from apex_math import parse_equation

            parse_equation(candidate)
        else:
            parse_expression(candidate)
        return True
    except ParseError:
        return False


def compute_confidence(q: QuestionDict) -> float:
    """根据结构完整性与答案合法性计算置信度 0-1。"""
    score = 0.0
    # 题干（必需）。
    if q.content and len(q.content.strip()) >= 4:
        score += 0.3
    # 分类合理。
    if q.category in _KNOWN_CATEGORIES:
        score += 0.2
    elif q.category:
        score += 0.05
    # 求解目标。
    if q.goal:
        score += 0.1
    # 答案合法。
    if q.answer:
        score += 0.15 if check_answer_parseable(q.answer) else 0.0
    # 题型已知。
    if q.question_type is not QuestionType.UNKNOWN:
        score += 0.1
    # 知识点。
    if q.knowledge_points:
        score += 0.15
    # 本地兜底解析整体打折。
    if q.source is ParseSource.LOCAL:
        score *= 0.7
    return round(min(1.0, score), 4)


def validate_question(q: QuestionDict) -> QuestionDict:
    """校验题目解析结果，填充 issues / confidence / needs_review。

    Args:
        q: 解析得到的题目。

    Returns:
        校验后的同一对象（原地更新）。

    Examples:
        >>> from apex_parser.models import QuestionDict
        >>> q = validate_question(QuestionDict(content="求 x^2 的导数", category="导数",
        ...     goal="求导", answer="2x"))
        >>> q.confidence > 0
        True
    """
    issues: list[str] = []
    if not q.content or len(q.content.strip()) < 4:
        issues.append("题干为空或过短")
    if q.category and q.category not in _KNOWN_CATEGORIES:
        issues.append(f"未知一级分类：{q.category}")
    if not q.category:
        issues.append("缺少分类")
        # 用 apex-math 分类器补一个建议分类。
        guessed = classify(q.content)
        if guessed.problem_type.value != "未知":
            issues.append(f"建议分类参考：{guessed.problem_type.value}")
    if q.answer and not check_answer_parseable(q.answer):
        issues.append("答案无法解析为合法数学表达式")
    if not (0.0 <= q.difficulty <= 1.0):
        issues.append("难度系数超出 0-1 范围")
        q.difficulty = min(1.0, max(0.0, q.difficulty))

    q.issues = issues
    q.confidence = compute_confidence(q)
    q.needs_review = q.needs_review or q.confidence < _REVIEW_THRESHOLD or bool(
        [i for i in issues if "题干" in i or "无法解析" in i]
    )
    return q
