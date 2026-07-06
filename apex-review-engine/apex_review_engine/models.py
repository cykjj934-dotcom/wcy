"""apex-review-engine 数据模型与周期工具。"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Any

from .exceptions import InvalidPeriodError


class PeriodType(str, Enum):
    """复盘周期类型。"""

    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


@dataclass(frozen=True, slots=True)
class Period:
    """一个复盘周期（左闭右闭日期区间）。"""

    period_type: PeriodType
    start: date
    end: date
    label: str

    @property
    def start_iso(self) -> str:
        return self.start.isoformat()

    @property
    def end_iso(self) -> str:
        return self.end.isoformat()

    @property
    def end_exclusive_iso(self) -> str:
        """区间右端的次日（用于 ``created_at < end_exclusive`` 的半开查询）。"""
        return (self.end + timedelta(days=1)).isoformat()

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @classmethod
    def for_week(cls, reference: date) -> "Period":
        """包含 ``reference`` 的自然周（周一至周日）。"""
        monday = reference - timedelta(days=reference.weekday())
        sunday = monday + timedelta(days=6)
        week_no = reference.isocalendar().week
        return cls(PeriodType.WEEKLY, monday, sunday, f"第 {week_no} 周")

    @classmethod
    def for_month(cls, year: int, month: int) -> "Period":
        """某年某月。"""
        if not 1 <= month <= 12:
            raise InvalidPeriodError(
                f"非法月份：{month}。修复建议：month 取 1-12。"
            )
        last = calendar.monthrange(year, month)[1]
        return cls(
            PeriodType.MONTHLY, date(year, month, 1), date(year, month, last),
            f"{year} 年 {month} 月",
        )

    @classmethod
    def for_quarter(cls, year: int, quarter: int) -> "Period":
        """某年某季度（1-4）。"""
        if not 1 <= quarter <= 4:
            raise InvalidPeriodError(
                f"非法季度：{quarter}。修复建议：quarter 取 1-4。"
            )
        first_month = (quarter - 1) * 3 + 1
        last_month = first_month + 2
        last_day = calendar.monthrange(year, last_month)[1]
        return cls(
            PeriodType.QUARTERLY, date(year, first_month, 1), date(year, last_month, last_day),
            f"{year} 年 Q{quarter}",
        )


@dataclass(slots=True)
class Overview:
    """本期学习概览。"""

    total: int = 0  # 做题数
    correct: int = 0
    wrong: int = 0
    new_questions: int = 0  # 本期新增题目
    new_knowledge: int = 0  # 本期涉及的新知识点数
    feynman_count: int = 0  # 费曼输出次数

    @property
    def accuracy(self) -> float:
        return round(self.correct / self.total, 4) if self.total else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total, "correct": self.correct, "wrong": self.wrong,
            "new_questions": self.new_questions, "new_knowledge": self.new_knowledge,
            "feynman_count": self.feynman_count, "accuracy": self.accuracy,
        }


@dataclass(slots=True)
class FrequentError:
    """高频错误。"""

    rank: int
    error_type: str
    count: int
    scenarios: list[str] = field(default_factory=list)  # 典型场景（分类）
    example_question_id: int | None = None
    root_cause: str = ""
    avoidance: str = ""  # 避坑口诀/方法
    recommended_question_ids: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank, "error_type": self.error_type, "count": self.count,
            "scenarios": list(self.scenarios), "example_question_id": self.example_question_id,
            "root_cause": self.root_cause, "avoidance": self.avoidance,
            "recommended_question_ids": list(self.recommended_question_ids),
        }


@dataclass(slots=True)
class MasteryChange:
    """知识点掌握度变化。"""

    knowledge_id: int
    name: str
    before: float  # 0-1
    after: float
    direction: str  # up / down / flat

    @property
    def delta(self) -> float:
        return round(self.after - self.before, 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id, "name": self.name,
            "before": round(self.before, 4), "after": round(self.after, 4),
            "direction": self.direction, "delta": self.delta,
        }


@dataclass(slots=True)
class WeakPointPush:
    """薄弱知识点及其推送的练习题。"""

    knowledge_id: int
    name: str
    mastery: float  # 0-1
    level: str  # red / yellow / green
    recommended_question_ids: list[int] = field(default_factory=list)
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id, "name": self.name,
            "mastery": round(self.mastery, 4), "level": self.level,
            "recommended_question_ids": list(self.recommended_question_ids),
            "suggestion": self.suggestion,
        }


@dataclass(slots=True)
class TrendPoint:
    """趋势图上的一个数据点。"""

    label: str
    accuracy: float
    count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"label": self.label, "accuracy": round(self.accuracy, 4), "count": self.count}


@dataclass(slots=True)
class Handbook:
    """个人避坑手册。"""

    period: Period
    overview: Overview
    top_errors: list[FrequentError] = field(default_factory=list)
    methodology: list[str] = field(default_factory=list)
    mastery_changes: list[MasteryChange] = field(default_factory=list)
    next_focus: list[str] = field(default_factory=list)
    source: str = "local"


@dataclass(slots=True)
class ReviewResult:
    """一次复盘的完整结果。"""

    period: Period
    title: str
    overview: Overview
    weak_points: list[WeakPointPush] = field(default_factory=list)
    mastery_changes: list[MasteryChange] = field(default_factory=list)
    methodology: list[str] = field(default_factory=list)
    next_focus: list[str] = field(default_factory=list)
    handbook: Handbook | None = None
    trend: list[TrendPoint] = field(default_factory=list)
    content_markdown: str = ""
    review_id: int | None = None  # 持久化到 reviews 表后的 id

    def to_dict(self) -> dict[str, Any]:
        return {
            "period": {"type": self.period.period_type.value, "label": self.period.label,
                       "start": self.period.start_iso, "end": self.period.end_iso},
            "title": self.title,
            "overview": self.overview.to_dict(),
            "weak_points": [w.to_dict() for w in self.weak_points],
            "mastery_changes": [m.to_dict() for m in self.mastery_changes],
            "methodology": list(self.methodology),
            "next_focus": list(self.next_focus),
            "trend": [t.to_dict() for t in self.trend],
            "review_id": self.review_id,
        }
