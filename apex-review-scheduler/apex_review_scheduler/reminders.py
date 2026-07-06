"""复习提醒：每日学习、连胜将断、超期复习、里程碑。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from apex_db import Database
from apex_fsrs import ReviewScheduler


class ReminderType(str, Enum):
    """提醒类型。"""

    DAILY_STUDY = "daily_study"  # 今日还没学习
    STREAK_AT_RISK = "streak_at_risk"  # 连胜即将中断
    OVERDUE = "overdue"  # 有超期复习
    MILESTONE = "milestone"  # 新里程碑


@dataclass(slots=True)
class Reminder:
    """一条提醒。"""

    type: ReminderType
    message: str
    priority: int  # 数字越大越紧急


def generate_reminders(
    db: Database,
    *,
    studied_today: bool = False,
    current_streak: int = 0,
    evening_hour: int = 20,
    now: datetime | None = None,
    scheduler: ReviewScheduler | None = None,
) -> list[Reminder]:
    """生成当前应展示的提醒列表（按优先级降序）。

    Args:
        db: 数据库。
        studied_today: 今日是否已学习。
        current_streak: 当前连胜天数。
        evening_hour: 「晚上」阈值小时（到点还没学就提醒）。
        now: 当前时间。
        scheduler: FSRS 调度器，缺省自建。

    Returns:
        :class:`Reminder` 列表。
    """
    now = now or datetime.now()
    sched = scheduler or ReviewScheduler(db)
    reminders: list[Reminder] = []

    # 超期复习提醒。
    overdue = sum(1 for item in sched.get_due_items(now=now) if item.overdue_days > 0)
    if overdue > 0:
        reminders.append(Reminder(
            ReminderType.OVERDUE, f"有 {overdue} 道题已超期，尽快复习以巩固记忆。", priority=70
        ))

    # 连胜即将中断（晚上还没学且有连胜）。
    if not studied_today and current_streak > 0 and now.hour >= evening_hour:
        reminders.append(Reminder(
            ReminderType.STREAK_AT_RISK,
            f"今天的连胜（{current_streak} 天）还没保住哦，别让它断了！", priority=90,
        ))

    # 每日学习提醒（晚上还没学）。
    if not studied_today and now.hour >= evening_hour:
        reminders.append(Reminder(
            ReminderType.DAILY_STUDY, "今天还没开始学习，来做几道题吧。", priority=50
        ))

    reminders.sort(key=lambda r: r.priority, reverse=True)
    return reminders


def milestone_reminder(streak: int) -> Reminder | None:
    """连胜达到里程碑时生成庆祝提醒。"""
    milestones = {7: "七日连斩", 30: "月度战士", 100: "百日传说", 365: "年度传奇"}
    if streak in milestones:
        return Reminder(
            ReminderType.MILESTONE,
            f"🎉 恭喜达成「{milestones[streak]}」（连续 {streak} 天）！", priority=100,
        )
    return None
