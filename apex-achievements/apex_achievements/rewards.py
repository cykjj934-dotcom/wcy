"""成就奖励。"""

from __future__ import annotations

from .models import RARITY_XP, Rarity


def reward_for(rarity: Rarity | str) -> int:
    """返回某稀有度的奖励 XP（普通 10 / 稀有 50 / 史诗 200 / 传说 1000）。

    Examples:
        >>> reward_for(Rarity.LEGENDARY)
        1000
        >>> reward_for("rare")
        50
    """
    if isinstance(rarity, str):
        rarity = Rarity(rarity)
    return RARITY_XP[rarity]


def total_possible_xp() -> int:
    """所有成就解锁可获得的总 XP。"""
    from .definitions import ACHIEVEMENTS

    return sum(a.xp_reward for a in ACHIEVEMENTS)
