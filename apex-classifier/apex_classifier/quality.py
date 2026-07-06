"""题目质量评估：基于特征自动判断好题/经典题/易错题/母题/陷阱题。"""

from __future__ import annotations

from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import QualityAssessment
from .prompts import quality_prompt

_logger = get_logger("apex.classifier")

# 各特征的关键词线索。
_TRAP_HINTS = ["易错", "陷阱", "注意", "忽略", "误区", "讨论", "定义域"]
_MOTHER_HINTS = ["母题", "一题多解", "变式"]
_CLASSIC_HINTS = ["高考真题", "经典", "压轴"]


def assess_quality_local(
    text: str,
    *,
    solution_count: int = 0,
    knowledge_count: int = 0,
    difficulty: float = 0.5,
    comprehensiveness: float = 0.0,
) -> QualityAssessment:
    """本地启发式质量评估。

    Args:
        text: 题目文本。
        solution_count: 解法数量（多解→好题/母题线索）。
        knowledge_count: 涉及知识点数（综合度）。
        difficulty: 难度。
        comprehensiveness: 综合度 0-1。

    Returns:
        :class:`QualityAssessment`。

    Examples:
        >>> a = assess_quality_local("含参讨论易错题", solution_count=3, knowledge_count=4)
        >>> a.is_error_prone
        True
    """
    reasons: list[str] = []
    score = 0.3

    # 综合度：知识点多 + 难度适中偏上。
    comp = comprehensiveness or min(1.0, knowledge_count / 4.0)
    score += 0.25 * comp
    if knowledge_count >= 3:
        reasons.append(f"综合度高（涉及 {knowledge_count} 个知识点）")

    # 多解 → 好题/母题。
    is_mother = solution_count >= 3 or any(h in text for h in _MOTHER_HINTS)
    if solution_count >= 2:
        score += 0.2
        reasons.append(f"一题多解（{solution_count} 种解法）")

    # 难度加成（适中偏难更有价值）。
    if 0.5 <= difficulty <= 0.85:
        score += 0.15
    elif difficulty > 0.85:
        score += 0.1
        reasons.append("高难度压轴题")

    is_trap = any(h in text for h in _TRAP_HINTS)
    is_error_prone = is_trap or "易错" in text
    if is_error_prone:
        reasons.append("含易错/陷阱点")
    is_classic = any(h in text for h in _CLASSIC_HINTS)
    if is_classic:
        score += 0.1
        reasons.append("经典/高考真题")

    score = round(min(1.0, score), 4)
    is_good = score >= 0.6

    return QualityAssessment(
        quality_score=score,
        is_good=is_good,
        is_classic=is_classic,
        is_error_prone=is_error_prone,
        is_mother=is_mother,
        is_trap=is_trap,
        reasons=reasons,
    )


def assess_quality(
    text: str, client: DeepSeekClient | None = None, **local_kwargs
) -> QualityAssessment:
    """质量评估：有 AI 用 AI，失败回退本地。"""
    if client is None:
        return assess_quality_local(text, **local_kwargs)
    try:
        from apex_deepseek import ChatMessage, Role

        data = client.chat_structured(
            [ChatMessage(Role.USER, quality_prompt(text))],
            required_keys=["quality_score"],
            call_type="error_analysis",
        )
        return QualityAssessment(
            quality_score=float(data.get("quality_score", 0.5)),
            is_good=bool(data.get("is_good", False)),
            is_classic=bool(data.get("is_classic", False)),
            is_error_prone=bool(data.get("is_error_prone", False)),
            is_mother=bool(data.get("is_mother", False)),
            is_trap=bool(data.get("is_trap", False)),
            reasons=list(data.get("reasons", [])),
        )
    except DeepSeekError as exc:
        _logger.warning("AI 质量评估失败，回退本地：%s", exc)
        return assess_quality_local(text, **local_kwargs)
