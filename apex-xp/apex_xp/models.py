"""apex-xp 数据模型。"""

from __future__ import annotations

from typing import Any

from dataclasses import dataclass, field


@dataclass(slots=True)
class XPResult:
    """一次作答的 XP 计算结果。"""

    xp: int  # 最终获得 XP
    base: float = 0.0  # 基础 XP（含对错/难度/新旧）
    bonus_multiplier: float = 1.0  # 加成倍率（连胜/完美/费曼/苏格拉底）
    anti_cheat_multiplier: float = 1.0  # 防刷综合倍率（每日上限/新题递减/异常）
    breakdown: dict[str, Any] = field(default_factory=dict)  # 透明明细
    is_wrong: bool = False  # 是否答错（用于前端展示"经验教训"提示）


@dataclass(slots=True)
class LevelInfo:
    """等级信息。"""

    level: int
    title: str
    current_xp: int  # 当前总 XP
    xp_into_level: int  # 本级已积累 XP
    xp_for_next: int  # 升下一级还需 XP
    level_start_xp: int  # 本级起始总 XP
    next_level_xp: int  # 下一级起始总 XP

    @property
    def progress(self) -> float:
        """本级进度 0-1。"""
        span = self.next_level_xp - self.level_start_xp
        return round(self.xp_into_level / span, 4) if span > 0 else 1.0


@dataclass(slots=True)
class DailyGoalStatus:
    """每日目标状态。"""

    goal: int
    earned: int
    achieved: bool
    progress: float  # 0-1
    bonus_awarded: int = 0  # 达成奖励 XP
