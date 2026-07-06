"""apex-streak 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(slots=True)
class StreakInfo:
    """连胜信息。"""

    current: int  # 当前连续天数
    longest: int  # 历史最长
    title: str  # 连胜称号
    at_risk: bool = False  # 今日是否尚未保住


@dataclass(slots=True)
class ProtectionState:
    """连胜保护状态（按月重置；由调用方持久化）。"""

    free_repairs_used: int = 0  # 本月已用免费修复
    freezes_used: int = 0  # 本月已用冻结
    frozen_dates: set[str] = field(default_factory=set)  # 已冻结的日期（ISO）

    def reset_month(self) -> None:
        """月初重置配额。"""
        self.free_repairs_used = 0
        self.freezes_used = 0
        self.frozen_dates.clear()
