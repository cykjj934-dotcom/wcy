"""连胜提醒。"""

from __future__ import annotations

from datetime import datetime

from .rewards import next_milestone, streak_title


def streak_reminder(
    *,
    studied_today: bool,
    current_streak: int,
    now: datetime | None = None,
    evening_hour: int = 20,
) -> str | None:
    """晚上还没学习且有连胜时，返回提醒文案；否则 None。

    Examples:
        >>> from datetime import datetime
        >>> streak_reminder(studied_today=False, current_streak=10,
        ...     now=datetime(2026, 6, 21, 21, 0))
        '今天的连胜（10 天）还没保住哦，别让它断了！'
    """
    now = now or datetime.now()
    if studied_today or current_streak <= 0:
        return None
    if now.hour >= evening_hour:
        return f"今天的连胜（{current_streak} 天）还没保住哦，别让它断了！"
    return None


def near_record_reminder(current_streak: int, longest_streak: int) -> str | None:
    """连胜即将破纪录时的提醒。"""
    if longest_streak > 0 and current_streak == longest_streak - 1:
        return f"再坚持 1 天就能打破你的最长连胜纪录（{longest_streak} 天）！"
    return None


def milestone_progress_reminder(current_streak: int) -> str | None:
    """临近下一个里程碑时的鼓励。"""
    nxt = next_milestone(current_streak)
    if nxt is None:
        return None
    days, reward = nxt
    remaining = days - current_streak
    if remaining <= 3:
        return f"再 {remaining} 天达成「{streak_title(days)}」里程碑，奖励 {reward} XP！"
    return None
