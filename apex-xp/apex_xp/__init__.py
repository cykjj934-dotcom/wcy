"""apex-xp — Project Apex 经验值与等级系统。

类似多邻国的 XP 系统：做题获得 XP、升级解锁称号、每日目标、防刷机制。

典型用法::

    from apex_xp import calculate_xp, level_info, award_xp
    result = calculate_xp(is_correct=True, difficulty=0.9, is_new=True, streak_days=7)
    info = level_info(2500)   # info.level, info.title, info.progress
"""

from __future__ import annotations

from .calculator import (
    BASE_XP,
    calculate_xp,
    detect_anomaly,
    difficulty_weight,
    new_card_decay,
    repeat_factor,
    streak_bonus,
)
from .daily_goal import GOAL_ACHIEVE_BONUS, award_goal_bonus, daily_goal_status
from .exceptions import InvalidLevelError, InvalidXPError, XPError
from .levels import (
    did_level_up,
    level_for_xp,
    level_info,
    title_for_level,
    xp_for_level,
)
from .models import DailyGoalStatus, LevelInfo, XPResult
from .stats import (
    award_xp,
    month_xp,
    summary,
    today_xp,
    total_xp,
    week_xp,
    xp_trend,
)

__all__ = [
    "BASE_XP",
    "DailyGoalStatus",
    "GOAL_ACHIEVE_BONUS",
    "InvalidLevelError",
    "InvalidXPError",
    "LevelInfo",
    "XPError",
    "XPResult",
    "award_goal_bonus",
    "award_xp",
    "calculate_xp",
    "daily_goal_status",
    "detect_anomaly",
    "did_level_up",
    "difficulty_weight",
    "level_for_xp",
    "level_info",
    "month_xp",
    "new_card_decay",
    "repeat_factor",
    "streak_bonus",
    "summary",
    "title_for_level",
    "today_xp",
    "total_xp",
    "week_xp",
    "xp_for_level",
    "xp_trend",
]

__version__ = "0.1.0"
