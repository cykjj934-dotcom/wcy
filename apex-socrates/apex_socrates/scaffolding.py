"""动态脚手架教学技术。

摒弃固定 5 档标准化提示：根据**错误类型**给出针对性引导，并按以下机制动态调整：

- 用户答对 → 脚手架升高（提示更抽象，给更多思考空间）
- 用户答错 → 脚手架降低（提示更具体，给更多支撑）
- 连续答对 → 提升题目难度建议
- 连续答错 → 降低提示层级、补充基础概念

注：本模块的层级编号约定为「数字越大越具体」（Level 1 方向 … Level 6 答案），与
卡壳兜底阶梯一致。
"""

from __future__ import annotations

from .hint_levels import MAX_LEVEL, MIN_LEVEL, clamp_level, ladder_level, level_to_kind
from .models import ErrorAnalysis, HintKind, ScaffoldDecision, SocraticErrorType

# 各错误类型的引导策略说明（对齐规格「引导策略」列）。
_STRATEGY_NOTE: dict[SocraticErrorType, str] = {
    SocraticErrorType.CALCULATION_SLIP: "轻微提示：思路对，指出可能算错的那一步，让学生自查。",
    SocraticErrorType.FORMULA_ERROR: "提示公式的正确形式，引导回忆公式条件与位置。",
    SocraticErrorType.CONCEPT_CONFUSION: "降低引导门槛：用反例或类比暴露概念漏洞。",
    SocraticErrorType.METHOD_IMPROPER: "引导换个思路，提示更简洁或更合适的方法。",
    SocraticErrorType.NO_IDEA: "从最基础开始，一步步搭脚手架（先读条件、再定目标）。",
    SocraticErrorType.UNKNOWN: "稳步引导，逐步确认理解。",
    SocraticErrorType.CORRECT: "回答正确，给予肯定。",
}


def next_scaffold_level(current_level: int, *, was_correct: bool) -> int:
    """动态脚手架的连续调整：答对升高（更抽象→更小），答错降低（更具体→更大）。

    Args:
        current_level: 当前层级。
        was_correct: 本轮是否答对。

    Returns:
        调整后的层级（钳制 1-6）。

    Examples:
        >>> next_scaffold_level(3, was_correct=False)
        4
        >>> next_scaffold_level(3, was_correct=True)
        2
    """
    delta = -1 if was_correct else 1
    return clamp_level(current_level + delta)


def recommend_difficulty(correct_streak: int, wrong_streak: int) -> str:
    """根据连胜/连败给出题目难度建议。

    Args:
        correct_streak: 连续答对次数。
        wrong_streak: 连续答错次数。

    Returns:
        ``提升`` / ``保持`` / ``降低``。
    """
    if correct_streak >= 2:
        return "提升"
    if wrong_streak >= 2:
        return "降低"
    return "保持"


def decide_scaffold(
    analysis: ErrorAnalysis,
    *,
    wrong_count: int,
    correct_streak: int = 0,
    max_rounds: int = 5,
) -> ScaffoldDecision:
    """根据错误分析与历史，给出本轮脚手架决策。

    Args:
        analysis: 错误分析结果。
        wrong_count: 本题累计答错次数（答对时忽略）。
        correct_streak: 连续答对次数。
        max_rounds: 引导轮数上限；超过后进入兜底给答案。

    Returns:
        :class:`ScaffoldDecision`。

    Examples:
        >>> from apex_socrates.models import ErrorAnalysis, SocraticErrorType
        >>> d = decide_scaffold(ErrorAnalysis(SocraticErrorType.NO_IDEA), wrong_count=1)
        >>> d.hint_level
        1
    """
    if analysis.is_correct:
        return ScaffoldDecision(
            hint_level=MIN_LEVEL,
            hint_kind=HintKind.DIRECTION,
            strategy_note=_STRATEGY_NOTE[SocraticErrorType.CORRECT]
            + ("连续答对，建议提升难度。" if correct_streak >= 2 else ""),
            give_full_answer=False,
            difficulty_suggestion=recommend_difficulty(correct_streak, 0),
        )

    give_full = wrong_count > max_rounds  # 第 max_rounds+1 次错 → 兜底给答案
    # 卡壳兜底阶梯是安全网：随答错次数单调加深，错误类型只能在其基础上「更具体」，
    # 不能把层级压到阶梯之下（否则第 5 次错拿不到完整思路）。
    level = ladder_level(wrong_count)

    # 概念混淆：尽早给更具体的反例/类比（在阶梯基础上更进一步，但不抢跑到兜底）。
    if analysis.error_type is SocraticErrorType.CONCEPT_CONFUSION and not give_full:
        level = clamp_level(min(level + 1, MAX_LEVEL - 1))

    if give_full:
        level = MAX_LEVEL

    note = _STRATEGY_NOTE.get(analysis.error_type, _STRATEGY_NOTE[SocraticErrorType.UNKNOWN])
    return ScaffoldDecision(
        hint_level=level,
        hint_kind=level_to_kind(level),
        strategy_note=note,
        give_full_answer=give_full,
        difficulty_suggestion=recommend_difficulty(0, wrong_count),
    )
