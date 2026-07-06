"""连胜里程碑奖励与称号。"""

from __future__ import annotations

# 连胜里程碑 -> 奖励 XP。
STREAK_MILESTONES: dict[int, int] = {7: 50, 30: 200, 100: 1000, 365: 5000}

# (天数上限, 称号)
STREAK_TITLES = (
    (6, "新手"), (29, "坚持者"), (99, "习惯养成"), (364, "自律达人"),
)
LEGEND_STREAK_TITLE = "年度传奇"


def milestone_reward(streak: int) -> int:
    """到达连胜里程碑时的奖励 XP（非里程碑返回 0）。

    Examples:
        >>> milestone_reward(7)
        50
        >>> milestone_reward(10)
        0
    """
    return STREAK_MILESTONES.get(streak, 0)


def streak_title(streak: int) -> str:
    """返回连胜称号。

    Examples:
        >>> streak_title(3)
        '新手'
        >>> streak_title(365)
        '年度传奇'
    """
    for ceiling, title in STREAK_TITLES:
        if streak <= ceiling:
            return title
    return LEGEND_STREAK_TITLE


def next_milestone(streak: int) -> tuple[int, int] | None:
    """返回下一个里程碑 ``(天数, 奖励)``，已超过最高里程碑返回 None。"""
    for days in sorted(STREAK_MILESTONES):
        if streak < days:
            return days, STREAK_MILESTONES[days]
    return None
