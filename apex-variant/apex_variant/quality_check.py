"""变式题质量评估与分级。

评估一道变式题相对原题的差异化程度与教育价值，给出 :class:`VariantQuality`。
相似度分级标准：

- 优秀变式：相似度 0.3-0.5（考点相同，形式差异大）
- 一般变式：相似度 0.5-0.7（可以接受）
- 差的变式：相似度 > 0.7（换汤不换药，丢弃）
"""

from __future__ import annotations

from typing import Any, Protocol

from .dedup import similarity_score, structural_equivalence
from .models import VariantGrade, VariantQuality, VariantType

# 难度差异 < 此值视为同难度（10%）。
_DIFFICULTY_SAME_EPS = 0.10
# 相似度过低（可能跑题）的下限。
_SIMILARITY_TOO_LOW = 0.30


class _HasProblemFields(Protocol):
    content: str
    answer: str
    difficulty: float


def _fields(obj: Any) -> tuple[str, str, float]:
    """从 Problem / Question / VariantCandidate 等对象中取出 (题面, 答案, 难度)。"""
    content = getattr(obj, "content", "") or ""
    answer = getattr(obj, "answer", "") or ""
    difficulty = float(getattr(obj, "difficulty", 0.5) or 0.0)
    return content, answer, difficulty


def grade_for_similarity(similarity: float) -> VariantGrade:
    """按相似度划分质量等级。

    Args:
        similarity: 相似度 0-1。

    Returns:
        :class:`VariantGrade`。

    Examples:
        >>> grade_for_similarity(0.4) is VariantGrade.EXCELLENT
        True
        >>> grade_for_similarity(0.8) is VariantGrade.POOR
        True
    """
    if similarity > 0.7:
        return VariantGrade.POOR
    if similarity > 0.5:
        return VariantGrade.GOOD
    return VariantGrade.EXCELLENT


def check_variant_quality(
    original_problem: _HasProblemFields,
    variant_problem: _HasProblemFields,
    variant_type: VariantType | str,
) -> VariantQuality:
    """评估变式题的质量和差异化程度。

    Args:
        original_problem: 原题（任意含 content/answer/difficulty 的对象）。
        variant_problem: 变式题（同上，通常是 :class:`VariantCandidate`）。
        variant_type: 变式类型（用于改进建议措辞）。

    Returns:
        :class:`VariantQuality`，含是否好变式、相似度、结构是否相同、难度差异与改进建议。

    Examples:
        >>> from apex_deepseek import Problem
        >>> q = check_variant_quality(Problem(content="求 y=log2(x^2-2x-3) 定义域"),
        ...     Problem(content="求 y=sqrt(2^x-4) 定义域"), VariantType.DOMAIN_TRAP)
        >>> q.is_good_variant
        True
    """
    o_content, o_answer, o_diff = _fields(original_problem)
    v_content, v_answer, v_diff = _fields(variant_problem)

    similarity = similarity_score(
        o_content, v_content, original_answer=o_answer, variant_answer=v_answer
    )
    structural_same = structural_equivalence(o_content, v_content)
    difficulty_delta = round(v_diff - o_diff, 4)
    grade = grade_for_similarity(similarity)

    suggestions: list[str] = []
    if similarity > 0.7:
        suggestions.append("题面与原题过于相似（换汤不换药），请更换题干场景或考察载体。")
    if structural_same:
        suggestions.append("数学结构与原题等价，仅替换了符号/数字，请改变题目结构。")
    if similarity < _SIMILARITY_TOO_LOW:
        suggestions.append("相似度过低，请确认变式仍考察原题的同一易错逻辑，避免跑题。")
    if abs(difficulty_delta) < _DIFFICULTY_SAME_EPS:
        suggestions.append("难度与原题基本相同，可考虑略微调整以形成梯度。")
    elif difficulty_delta > 0.25:
        suggestions.append("难度提升较大，注意循序渐进，避免跨度过大。")

    is_good = grade.acceptable and not structural_same

    return VariantQuality(
        is_good_variant=is_good,
        similarity_score=similarity,
        structural_same=structural_same,
        difficulty_delta=difficulty_delta,
        grade=grade,
        improvement_suggestions=suggestions,
    )
