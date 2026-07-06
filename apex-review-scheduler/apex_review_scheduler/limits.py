"""复习量控制：每日上限、新题/复习配比、超前/延后。"""

from __future__ import annotations

from dataclasses import dataclass

from .exceptions import InvalidLimitError


@dataclass(slots=True)
class ReviewLimits:
    """每日复习量限制配置。"""

    max_reviews_per_day: int = 200  # 每日最大复习量（防爆仓）
    new_per_day: int = 20  # 每日新题配额
    seconds_per_question: int = 90  # 单题预估耗时（用于估算总时长）
    allow_advance: bool = True  # 是否允许超前复习（快到期的提前做）
    advance_window_days: float = 1.0  # 超前窗口（天）

    def __post_init__(self) -> None:
        if self.max_reviews_per_day < 0 or self.new_per_day < 0:
            raise InvalidLimitError("复习量限制不能为负数。")


@dataclass(slots=True)
class LimitedSelection:
    """应用限额后的选题结果。"""

    due_ids: list[int]
    new_ids: list[int]
    dropped_due: int  # 因超限被推迟的到期题数

    @property
    def total(self) -> int:
        return len(self.due_ids) + len(self.new_ids)


def apply_limits(
    due_ids: list[int], new_ids: list[int], limits: ReviewLimits
) -> LimitedSelection:
    """对到期题与新题套用每日限额。

    到期题优先占用配额；剩余配额给新题（受 new_per_day 约束）。

    Args:
        due_ids: 到期题 id（已按优先级排序）。
        new_ids: 候选新题 id。
        limits: 限额配置。

    Returns:
        :class:`LimitedSelection`。

    Examples:
        >>> sel = apply_limits([1, 2, 3], [4, 5], ReviewLimits(max_reviews_per_day=2, new_per_day=5))
        >>> sel.due_ids
        [1, 2]
        >>> sel.dropped_due
        1
    """
    capped_due = due_ids[: limits.max_reviews_per_day]
    dropped = len(due_ids) - len(capped_due)

    remaining = max(0, limits.max_reviews_per_day - len(capped_due))
    new_allow = min(limits.new_per_day, remaining)
    capped_new = new_ids[:new_allow]

    return LimitedSelection(due_ids=capped_due, new_ids=capped_new, dropped_due=dropped)


def estimate_minutes(question_count: int, limits: ReviewLimits) -> float:
    """估算完成给定题量所需的分钟数。"""
    return round(question_count * limits.seconds_per_question / 60.0, 1)
