"""apex-review-scheduler — Project Apex 复习调度器。

智能安排每日复习：平衡新题与复习、控制复习量、多种复习模式、复习提醒。

典型用法::

    from apex_review_scheduler import get_daily_plan, build_queue, ReviewMode
    plan = get_daily_plan(db)
    print(plan.due_count, plan.new_count, plan.est_minutes)
"""

from __future__ import annotations

from .daily_plan import DailyPlan, get_daily_plan
from .exceptions import InvalidLimitError, InvalidModeError, SchedulerError
from .limits import LimitedSelection, ReviewLimits, apply_limits, estimate_minutes
from .modes import ReviewMode, build_queue
from .reminders import Reminder, ReminderType, generate_reminders, milestone_reminder

__all__ = [
    "DailyPlan",
    "InvalidLimitError",
    "InvalidModeError",
    "LimitedSelection",
    "Reminder",
    "ReminderType",
    "ReviewLimits",
    "ReviewMode",
    "SchedulerError",
    "apply_limits",
    "build_queue",
    "estimate_minutes",
    "generate_reminders",
    "get_daily_plan",
    "milestone_reminder",
]

__version__ = "0.1.0"
