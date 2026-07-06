"""每日 XP 目标。"""

from __future__ import annotations

from .models import DailyGoalStatus

# 达成每日目标的额外奖励 XP。
GOAL_ACHIEVE_BONUS = 20


def daily_goal_status(earned: int, goal: int) -> DailyGoalStatus:
    """计算每日目标状态。

    Args:
        earned: 今日已获得 XP。
        goal: 每日目标 XP。

    Returns:
        :class:`DailyGoalStatus`。

    Examples:
        >>> s = daily_goal_status(120, 100)
        >>> s.achieved
        True
        >>> s.progress
        1.0
    """
    goal = max(1, goal)
    achieved = earned >= goal
    progress = min(1.0, round(earned / goal, 4))
    return DailyGoalStatus(
        goal=goal, earned=earned, achieved=achieved, progress=progress
    )


def award_goal_bonus(earned: int, goal: int, *, already_awarded: bool = False) -> int:
    """若首次达成目标则返回奖励 XP，否则 0。

    Args:
        earned: 今日 XP。
        goal: 每日目标。
        already_awarded: 今日是否已发过达成奖励。

    Returns:
        本次应发的奖励 XP。
    """
    if already_awarded:
        return 0
    return GOAL_ACHIEVE_BONUS if earned >= goal else 0
