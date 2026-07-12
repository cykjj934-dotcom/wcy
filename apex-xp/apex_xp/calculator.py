"""XP 计算：简洁版（3 参数）。

设计原则：
- 只保留生产环境中实际使用的参数（is_correct, difficulty, duration_seconds）
- 其他 9 个参数（is_new, streak_days, perfect, feynman, socratic,
  question_attempt_today, daily_new_count, daily_xp_already_earned, base_xp）
  从未在生产代码中传入，属于死代码，已移除
- 公式透明可解释，breakdown 保留以便前端展示

参考：Duolingo 的 XP 系统设计——简单、即时反馈、鼓励挑战。
"""

from __future__ import annotations

from .exceptions import InvalidXPError
from .models import XPResult

# 基础 XP。
BASE_XP = 10.0

# 难度系数（简单/中等/困难/压轴）。
DIFFICULTY_WEIGHTS = ((0.35, 0.7), (0.65, 1.0), (0.85, 1.5), (1.01, 2.0))

# 异常检测：单题用时低于此秒数视为刷 XP。
FAST_THRESHOLD_SECONDS = 10
ANOMALY_FACTOR = 0.5


def difficulty_weight(difficulty: float) -> float:
    """返回难度系数（简单 0.7 / 中等 1.0 / 困难 1.5 / 压轴 2.0）。"""
    for threshold, weight in DIFFICULTY_WEIGHTS:
        if difficulty < threshold:
            return weight
    return 2.0


def detect_anomaly(duration_seconds: float | None) -> bool:
    """是否疑似异常作答（速度过快）。"""
    return duration_seconds is not None and 0 <= duration_seconds < FAST_THRESHOLD_SECONDS


def calculate_xp(
    *,
    is_correct: bool,
    difficulty: float = 0.5,
    duration_seconds: float | None = None,
    base_xp: float = BASE_XP,
) -> XPResult:
    """计算一次作答获得的 XP。

    Args:
        is_correct: 是否答对。
        difficulty: 题目难度 0-1（决定难度系数）。
        duration_seconds: 本次用时（异常检测，防刷）。
        base_xp: 基础 XP 值。

    Returns:
        :class:`XPResult`，含最终 XP 与透明明细。

    Raises:
        InvalidXPError: base_xp 为负。

    Examples:
        >>> r = calculate_xp(is_correct=True, difficulty=0.9)
        >>> r.xp > 0
        True
        >>> r = calculate_xp(is_correct=False, difficulty=0.9)
        >>> r.xp
        1
    """
    if base_xp < 0:
        raise InvalidXPError("基础 XP 不能为负。")

    # 答错给少量经验 XP（鼓励尝试，但不是完整奖励）
    if not is_correct:
        return XPResult(
            xp=1,
            base=0,
            bonus_multiplier=1.0,
            anti_cheat_multiplier=1.0,
            breakdown={
                "correctness": 0.0,
                "reason": "答错仅给 1 XP 经验分，建议复习错题",
            },
            is_wrong=True,
        )

    diff_w = difficulty_weight(difficulty)
    anomaly = ANOMALY_FACTOR if detect_anomaly(duration_seconds) else 1.0

    xp = int(round(base_xp * diff_w * anomaly))

    return XPResult(
        xp=max(0, xp),
        base=round(base_xp * diff_w, 2),
        bonus_multiplier=1.0,
        anti_cheat_multiplier=round(anomaly, 4),
        breakdown={
            "difficulty_weight": diff_w,
            "anomaly_factor": anomaly,
        },
    )
