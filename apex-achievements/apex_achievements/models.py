"""apex-achievements 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Rarity(str, Enum):
    """成就稀有度。"""

    COMMON = "common"
    RARE = "rare"
    EPIC = "epic"
    LEGENDARY = "legendary"


# 稀有度 -> 奖励 XP。
RARITY_XP: dict[Rarity, int] = {
    Rarity.COMMON: 10,
    Rarity.RARE: 50,
    Rarity.EPIC: 200,
    Rarity.LEGENDARY: 1000,
}


@dataclass(slots=True, frozen=True)
class AchievementDef:
    """成就定义。"""

    key: str  # 唯一标识
    name: str
    description: str
    icon: str
    rarity: Rarity
    category: str  # 展示分组：连胜/题量/分类精通/质量/探索/稀有/概念掌握
    metric: str  # 在 context 中比较的指标键
    threshold: float

    @property
    def xp_reward(self) -> int:
        # 概念掌握类成就使用自定义 XP（见 definitions.py 中的 XP_OVERRIDE）
        return XP_OVERRIDE.get(self.key, RARITY_XP[self.rarity])


# 自定义 XP 覆盖（概念掌握类不使用稀有度默认值）
XP_OVERRIDE: dict[str, int] = {
    "mastery_5": 50,
    "mastery_15": 150,
    "mastery_30": 300,
}


@dataclass(slots=True)
class AchievementProgress:
    """某成就的当前进度。"""

    key: str
    name: str
    icon: str
    rarity: Rarity
    category: str
    unlocked: bool
    current: float
    threshold: float

    @property
    def progress(self) -> float:
        if self.threshold <= 0:
            return 1.0
        return round(min(1.0, self.current / self.threshold), 4)

    @property
    def remaining(self) -> float:
        return max(0.0, self.threshold - self.current)


@dataclass(slots=True)
class UnlockResult:
    """一次解锁结果。"""

    key: str
    name: str
    rarity: Rarity
    xp_reward: int
