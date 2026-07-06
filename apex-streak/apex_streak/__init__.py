"""apex-streak — Project Apex 连胜机制。

利用损失厌恶心理学：4 点跨天判定 + 有效学习日门槛（防打卡刷），里程碑奖励，
连胜保护（免费修复/XP 修复/冻结卡）。

典型用法::

    from apex_streak import current_streak, streak_title, StreakInfo
    streak = current_streak(db)
    title = streak_title(streak)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from apex_db import Database

from .calculator import (
    CUTOFF_HOUR,
    MIN_QUESTIONS,
    MIN_XP,
    current_streak,
    effective_date,
    is_valid_study_day,
    longest_streak,
    studied_today,
    valid_study_days,
)
from .exceptions import ProtectionError, StreakError
from .models import ProtectionState, StreakInfo
from .protection import (
    FREE_REPAIRS_PER_MONTH,
    FREEZES_PER_MONTH,
    XP_REPAIR_COST_PER_DAY,
    can_free_repair,
    can_freeze,
    protection_summary,
    use_free_repair,
    use_freeze,
    use_xp_repair,
    xp_repair_cost,
)
from .reminders import (
    milestone_progress_reminder,
    near_record_reminder,
    streak_reminder,
)
from .rewards import (
    STREAK_MILESTONES,
    milestone_reward,
    next_milestone,
    streak_title,
)


def get_streak_info(
    db: Database, *, now: datetime | None = None, frozen_dates: set[str] | None = None
) -> StreakInfo:
    """汇总连胜信息（当前/最长/称号/是否有风险）。

    Args:
        db: 数据库。
        now: 当前时间。
        frozen_dates: 冻结日期 ISO 集合。

    Returns:
        :class:`StreakInfo`。
    """
    cur = current_streak(db, now=now, frozen_dates=frozen_dates)
    return StreakInfo(
        current=cur,
        longest=max(cur, longest_streak(db)),
        title=streak_title(cur),
        at_risk=not studied_today(db, now=now),
    )


__all__ = [
    "CUTOFF_HOUR",
    "FREEZES_PER_MONTH",
    "FREE_REPAIRS_PER_MONTH",
    "MIN_QUESTIONS",
    "MIN_XP",
    "ProtectionError",
    "ProtectionState",
    "STREAK_MILESTONES",
    "StreakError",
    "StreakInfo",
    "XP_REPAIR_COST_PER_DAY",
    "can_free_repair",
    "can_freeze",
    "current_streak",
    "effective_date",
    "get_streak_info",
    "is_valid_study_day",
    "longest_streak",
    "milestone_progress_reminder",
    "milestone_reward",
    "near_record_reminder",
    "next_milestone",
    "protection_summary",
    "streak_reminder",
    "streak_title",
    "studied_today",
    "use_free_repair",
    "use_freeze",
    "use_xp_repair",
    "valid_study_days",
    "xp_repair_cost",
]

__version__ = "0.1.0"
