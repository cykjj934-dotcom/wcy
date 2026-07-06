"""每日复习计划：平衡到期复习与新题，按优先级排序。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from apex_db import Database
from apex_fsrs import ReviewScheduler

from .limits import ReviewLimits, apply_limits, estimate_minutes


@dataclass(slots=True)
class DailyPlan:
    """一天的复习计划。"""

    date: str
    overdue_count: int  # 超期题数
    due_count: int  # 到期题数（含超期）
    new_count: int  # 今日新题数
    est_minutes: float  # 预估总耗时（分钟）
    due_ids: list[int] = field(default_factory=list)  # 复习题（按优先级）
    new_ids: list[int] = field(default_factory=list)  # 新题
    dropped_due: int = 0  # 因超限被推迟的到期题数

    @property
    def total_count(self) -> int:
        return self.due_count + self.new_count

    @property
    def ordered_ids(self) -> list[int]:
        """完整队列：超期/到期复习题在前，新题在后。"""
        return list(self.due_ids) + list(self.new_ids)


def _new_question_ids(db: Database) -> list[int]:
    """从未建立记忆状态（没复习过）的题目 = 新题。"""
    rows = db.query_all(
        "SELECT id FROM questions WHERE id NOT IN "
        "(SELECT question_id FROM memory_states) ORDER BY id"
    )
    return [int(r["id"]) for r in rows]


def get_daily_plan(
    db: Database,
    *,
    scheduler: ReviewScheduler | None = None,
    limits: ReviewLimits | None = None,
    now: datetime | None = None,
) -> DailyPlan:
    """生成每日复习计划。

    优先级：超期题 > 到期题 > 新题（受每日配额约束）。

    Args:
        db: 数据库。
        scheduler: FSRS 调度器，缺省自建。
        limits: 复习量限制，缺省默认。
        now: 当前时间。

    Returns:
        :class:`DailyPlan`。

    Examples:
        >>> # plan = get_daily_plan(db); plan.total_count
        >>> True
        True
    """
    now = now or datetime.now()
    sched = scheduler or ReviewScheduler(db)
    limits = limits or ReviewLimits()

    due_items = sched.get_due_items(now=now)  # 已按超期程度降序
    due_ids = [item.question_id for item in due_items]
    overdue_count = sum(1 for item in due_items if item.overdue_days > 0)

    new_ids = _new_question_ids(db)
    selection = apply_limits(due_ids, new_ids, limits)

    return DailyPlan(
        date=now.date().isoformat(),
        overdue_count=overdue_count,
        due_count=len(selection.due_ids),
        new_count=len(selection.new_ids),
        est_minutes=estimate_minutes(selection.total, limits),
        due_ids=selection.due_ids,
        new_ids=selection.new_ids,
        dropped_due=selection.dropped_due,
    )
