"""五维评分体系。

对用户的费曼式讲解从五个维度评分（每维 0-20，总分 0-100）：准确性、完整性、清晰度、
简洁性、深度理解。AI 优先（apex-deepseek），失败或无 client 时用本地透明启发式兜底。
"""

from __future__ import annotations

import re
from typing import Any

from apex_deepseek import ChatMessage, DeepSeekClient, Problem, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import DIMENSION_MAX, FeynmanGrade, FiveDimScore

_logger = get_logger("apex.feynman")

# 每次费曼输出的基础 XP（最终 ×等级倍率）。
BASE_FEYNMAN_XP = 20.0

# 启发式信号词。
_CONNECTORS = ["因为", "所以", "因此", "首先", "其次", "然后", "接着", "于是", "由此", "可得", "综上"]
_DEPTH_MARKERS = ["本质", "为什么", "原理", "推导", "适用范围", "前提", "反例", "条件", "证明", "一般"]
_FILLERS = ["就是说", "那个", "反正", "嗯", "怎么说", "balabala", "等等等", "blabla"]


def grade_for_score(total: float) -> FeynmanGrade:
    """按总分划分费曼等级。

    Args:
        total: 总分 0-100。

    Returns:
        :class:`FeynmanGrade`。

    Examples:
        >>> grade_for_score(95) is FeynmanGrade.MASTER
        True
        >>> grade_for_score(30) is FeynmanGrade.NONE
        True
    """
    for grade in (
        FeynmanGrade.MASTER,
        FeynmanGrade.GOOD,
        FeynmanGrade.BASIC,
        FeynmanGrade.INSUFFICIENT,
    ):
        if total >= grade.min_score:
            return grade
    return FeynmanGrade.NONE


def feynman_xp(grade: FeynmanGrade, *, base_xp: float = BASE_FEYNMAN_XP) -> float:
    """根据等级计算费曼 XP（base × 等级倍率）。

    Args:
        grade: 费曼等级。
        base_xp: 基础 XP。

    Returns:
        本次费曼 XP（保留 1 位小数）。
    """
    return round(base_xp * grade.xp_multiplier, 1)


def _kp_coverage(explanation: str, knowledge_points: list[str]) -> float:
    if not knowledge_points:
        return 0.5  # 无标注知识点：中性。
    hit = sum(1 for kp in knowledge_points if kp and kp in explanation)
    return hit / len(knowledge_points)


def _count_any(text: str, words: list[str]) -> int:
    return sum(text.count(w) for w in words)


def _clamp_dim(value: float) -> float:
    return max(0.0, min(DIMENSION_MAX, round(value, 1)))


def local_score(
    problem: Problem, explanation: str, probe_answers: list[str] | None = None
) -> FiveDimScore:
    """本地启发式五维评分（透明、确定性，不调用 AI）。

    Args:
        problem: 题目。
        explanation: 用户讲解。
        probe_answers: 第 2 轮追问回答（用于加深「深度理解」与「完整性」）。

    Returns:
        :class:`FiveDimScore`。
    """
    text = explanation or ""
    length = len(text.strip())
    probe_answers = [a for a in (probe_answers or []) if a.strip()]
    probe_len = sum(len(a) for a in probe_answers)

    coverage = _kp_coverage(text, problem.knowledge_points)
    connectors = _count_any(text, _CONNECTORS)
    depth_markers = _count_any(text, _DEPTH_MARKERS) + _count_any(
        " ".join(probe_answers), _DEPTH_MARKERS
    )
    fillers = _count_any(text, _FILLERS)
    has_steps = bool(re.search(r"[0-9=+\-*/^]", text))
    mentions_answer = bool(problem.answer) and problem.answer.strip() in text

    if length < 8:
        # 几乎没讲：全维度低分。
        base = min(length, 8) / 8.0
        return FiveDimScore(
            accuracy=_clamp_dim(4 * base),
            completeness=_clamp_dim(3 * base),
            clarity=_clamp_dim(4 * base),
            conciseness=_clamp_dim(6 * base),
            depth=_clamp_dim(2 * base),
        )

    # 准确性：基线 + 知识点覆盖 + 提到答案。
    accuracy = 11 + coverage * 6 + (2 if mentions_answer else 0)
    # 完整性：知识点覆盖 + 逻辑步骤 + 追问补充。
    completeness = 4 + coverage * 8 + min(connectors, 4) + (4 if has_steps else 0)
    completeness += 2 if probe_answers else 0
    # 清晰度：逻辑连接词体现条理。
    clarity = 6 + min(connectors, 6) * 2.0
    # 简洁性：惩罚口水词与过长，奖励适中。
    conciseness = 18 - fillers * 3
    if length > 600:
        conciseness -= 4
    elif length < 30:
        conciseness -= 3
    # 深度理解：深度词 + 追问回答充实度。
    depth = 3 + min(depth_markers, 6) * 2.0
    if probe_len >= 20:
        depth += 3

    return FiveDimScore(
        accuracy=_clamp_dim(accuracy),
        completeness=_clamp_dim(completeness),
        clarity=_clamp_dim(clarity),
        conciseness=_clamp_dim(conciseness),
        depth=_clamp_dim(depth),
    )


_SCORE_PROMPT = """你是费曼答辩官，请对学生的讲解从五个维度评分（每维 0-20 分）。

【题目】{content}
【参考答案】{answer}
【学生讲解】{explanation}
【追问环节的回答】{probe_answers}

评分维度：
- 准确性：有没有说错概念、公式、结论
- 完整性：有没有遗漏关键步骤、前提条件
- 清晰度：逻辑清不清楚、有没有条理
- 简洁性：是不是自己的话、有没有废话套话
- 深度理解：有没有理解本质、能不能回答追问

请只输出 JSON（每项为 0-20 的数字）：
{{"accuracy": float, "completeness": float, "clarity": float,
"conciseness": float, "depth": float}}"""


def ai_score(
    client: DeepSeekClient,
    problem: Problem,
    explanation: str,
    probe_answers: list[str] | None = None,
) -> FiveDimScore:
    """调用 AI 进行五维评分。失败抛 :class:`DeepSeekError`（由上层兜底）。"""
    answers = "；".join(a for a in (probe_answers or []) if a.strip()) or "（无）"
    prompt = _SCORE_PROMPT.format(
        content=problem.content,
        answer=problem.answer or "（未提供）",
        explanation=explanation or "（空）",
        probe_answers=answers,
    )
    data: dict[str, Any] = client.chat_structured(
        [ChatMessage(Role.USER, prompt)],
        required_keys=["accuracy", "completeness", "clarity", "conciseness", "depth"],
        call_type="feynman_review",
    )
    return FiveDimScore(
        accuracy=_to_float(data.get("accuracy")),
        completeness=_to_float(data.get("completeness")),
        clarity=_to_float(data.get("clarity")),
        conciseness=_to_float(data.get("conciseness")),
        depth=_to_float(data.get("depth")),
    )


def score_explanation(
    problem: Problem,
    explanation: str,
    probe_answers: list[str] | None = None,
    *,
    client: DeepSeekClient | None = None,
) -> FiveDimScore:
    """对讲解做五维评分（AI 优先，失败/无 client 时本地兜底）。

    Args:
        problem: 题目。
        explanation: 用户讲解。
        probe_answers: 追问回答。
        client: 可选 DeepSeek 客户端。

    Returns:
        :class:`FiveDimScore`。
    """
    if client is not None:
        try:
            return ai_score(client, problem, explanation, probe_answers)
        except DeepSeekError as exc:
            _logger.warning("AI 评分失败，回退本地启发式：%s", exc)
    return local_score(problem, explanation, probe_answers)


def _to_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
