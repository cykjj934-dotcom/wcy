"""XP 计算：各种加成 + 防刷机制。

规则透明（结果含 breakdown），鼓励深度学习与挑战难题，抑制刷简单题。
"""

from __future__ import annotations

from .exceptions import InvalidXPError
from .models import XPResult

# 基础 XP。
BASE_XP = 10.0

# 难度系数（简单/中等/困难/压轴）。
DIFFICULTY_WEIGHTS = ((0.35, 0.7), (0.65, 1.0), (0.85, 1.5), (1.01, 2.0))

# 连胜加成（天数 -> 额外比例）。
STREAK_BONUS = ((100, 0.50), (30, 0.25), (7, 0.10))

# 完美/费曼/苏格拉底加成比例。
PERFECT_BONUS = 0.20
FEYNMAN_BONUS = 0.50
SOCRATIC_BONUS = 0.30

# 同题每日第 N 次的 XP 比例（防刷）。
REPEAT_FACTORS = (1.0, 0.5, 0.25)  # 第 1/2/3 次；第 4 次起 0

# 每日新题加成递减（累计新题数 -> 比例）。
NEW_DECAY = ((20, 1.0), (50, 0.75), (100, 0.50))  # 超过 100 道 -> 0.25
NEW_DECAY_TAIL = 0.25

# 每日 XP 软上限（参考 Duolingo 模式：超额后 bonus 归零）
DAILY_XP_SOFT_CAP = 300

# 异常检测：单题用时低于此秒数视为异常。
FAST_THRESHOLD_SECONDS = 10
ANOMALY_FACTOR = 0.5


def difficulty_weight(difficulty: float) -> float:
    """返回难度系数（简单 0.7 / 中等 1.0 / 困难 1.5 / 压轴 2.0）。"""
    for threshold, weight in DIFFICULTY_WEIGHTS:
        if difficulty < threshold:
            return weight
    return 2.0


def streak_bonus(streak_days: int) -> float:
    """返回连胜额外加成比例。"""
    for days, bonus in STREAK_BONUS:
        if streak_days >= days:
            return bonus
    return 0.0


def new_card_decay(daily_new_count: int) -> float:
    """每日新题加成递减系数（基于当日已学新题数）。"""
    for threshold, factor in NEW_DECAY:
        if daily_new_count < threshold:
            return factor
    return NEW_DECAY_TAIL


def repeat_factor(question_attempt_today: int) -> float:
    """同题当日第 N 次作答的 XP 比例（1-based）。"""
    if question_attempt_today <= 0:
        return 1.0
    idx = question_attempt_today - 1
    if idx < len(REPEAT_FACTORS):
        return REPEAT_FACTORS[idx]
    return 0.0


def detect_anomaly(duration_seconds: float | None) -> bool:
    """是否疑似异常作答（速度过快）。"""
    return duration_seconds is not None and 0 <= duration_seconds < FAST_THRESHOLD_SECONDS


def calculate_xp(
    *,
    is_correct: bool,
    difficulty: float = 0.5,
    is_new: bool = False,
    streak_days: int = 0,
    perfect: bool = False,
    feynman: bool = False,
    socratic: bool = False,
    question_attempt_today: int = 1,
    daily_new_count: int = 0,
    duration_seconds: float | None = None,
    daily_xp_already_earned: int = 0,  # 今日已获 XP（用于软上限）
    base_xp: float = BASE_XP,
) -> XPResult:
    """计算一次作答获得的 XP。

    Args:
        is_correct: 是否答对。
        difficulty: 题目难度 0-1（决定难度系数）。
        is_new: 是否新题（×1.5）。
        streak_days: 当前连胜天数（连胜加成）。
        perfect: 是否全对（+20%）。
        feynman: 是否写了费曼输出（+50%）。
        socratic: 是否用苏格拉底引导模式（+30%）。
        question_attempt_today: 这道题今天第几次作答（1-based，防刷）。
        daily_new_count: 今日已学新题数（新题加成递减）。
        duration_seconds: 本次用时（异常检测）。
        daily_xp_already_earned: 今日已获 XP 总量（用于软上限控制）。
        base_xp: 基础 XP。

    Returns:
        :class:`XPResult`，含最终 XP 与透明明细。

    Raises:
        InvalidXPError: base_xp 为负。

    Examples:
        >>> r = calculate_xp(is_correct=True, difficulty=0.9, is_new=True)
        >>> r.xp > 0
        True
        >>> calculate_xp(is_correct=True, question_attempt_today=4).xp
        0
    """
    if base_xp < 0:
        raise InvalidXPError("基础 XP 不能为负。")

    # 答错给少量经验 XP（鼓励尝试，但不是完整奖励）
    # 参考：答错给 1 XP 基础经验 + 标记为"经验教训"，提示复习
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

    correctness = 1.0 if is_correct else 0.5
    diff_w = difficulty_weight(difficulty)
    new_w = 1.5 if is_new else 1.0
    base = base_xp * correctness * diff_w * new_w

    # 加成（叠加为一个倍率）。
    bonus = streak_bonus(streak_days)
    if perfect:
        bonus += PERFECT_BONUS
    if feynman:
        bonus += FEYNMAN_BONUS
    if socratic:
        bonus += SOCRATIC_BONUS
    bonus_mult = 1.0 + bonus

    # 防刷综合倍率。
    rep = repeat_factor(question_attempt_today)
    new_decay = new_card_decay(daily_new_count) if is_new else 1.0
    anomaly = ANOMALY_FACTOR if detect_anomaly(duration_seconds) else 1.0
    anti_cheat = rep * new_decay * anomaly

    xp = int(round(base * bonus_mult * anti_cheat))

    # 每日 XP 软上限：超过 300 XP 后 bonus 归零（仅保留基础 XP × 难度 × 防刷）
    if daily_xp_already_earned >= DAILY_XP_SOFT_CAP:
        # 移除所有 bonus，只保留基础计算
        xp = int(round(base_xp * correctness * diff_w * anti_cheat))

    return XPResult(
        xp=max(0, xp),
        base=round(base, 2),
        bonus_multiplier=round(bonus_mult, 4),
        anti_cheat_multiplier=round(anti_cheat, 4),
        breakdown={
            "correctness": correctness,
            "difficulty_weight": diff_w,
            "new_weight": new_w,
            "streak_bonus": streak_bonus(streak_days),
            "perfect_bonus": PERFECT_BONUS if perfect else 0.0,
            "feynman_bonus": FEYNMAN_BONUS if feynman else 0.0,
            "socratic_bonus": SOCRATIC_BONUS if socratic else 0.0,
            "repeat_factor": rep,
            "new_decay": new_decay,
            "anomaly_factor": anomaly,
        },
    )
