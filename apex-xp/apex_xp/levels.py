"""等级系统：等级公式、称号、进度。

等级公式：level = floor(sqrt(total_xp / 100)) + 1
反推：到达等级 L 所需总 XP = (L-1)^2 × 100（每级所需递增）。
"""

from __future__ import annotations

import math

from .exceptions import InvalidLevelError
from .models import LevelInfo

# (等级上限, 称号)
TITLE_TIERS = (
    (10, "初学者"), (20, "入门者"), (30, "进阶者"), (50, "精通者"),
    (80, "大师"), (100, "宗师"),
)
LEGEND_TITLE = "传说"

_XP_PER_LEVEL_BASE = 100


def level_for_xp(total_xp: int) -> int:
    """由总 XP 计算等级。

    Examples:
        >>> level_for_xp(0)
        1
        >>> level_for_xp(100)
        2
        >>> level_for_xp(400)
        3
    """
    if total_xp < 0:
        raise InvalidLevelError("总 XP 不能为负。")
    return int(math.floor(math.sqrt(total_xp / _XP_PER_LEVEL_BASE))) + 1


def xp_for_level(level: int) -> int:
    """到达某等级所需的总 XP。

    Examples:
        >>> xp_for_level(1)
        0
        >>> xp_for_level(2)
        100
        >>> xp_for_level(3)
        400
    """
    if level < 1:
        raise InvalidLevelError("等级必须 ≥ 1。")
    return (level - 1) ** 2 * _XP_PER_LEVEL_BASE


def title_for_level(level: int) -> str:
    """返回等级称号。"""
    for ceiling, title in TITLE_TIERS:
        if level <= ceiling:
            return title
    return LEGEND_TITLE


def level_info(total_xp: int) -> LevelInfo:
    """返回完整等级信息（含本级进度）。

    Args:
        total_xp: 当前总 XP。

    Returns:
        :class:`LevelInfo`。

    Examples:
        >>> info = level_info(250)
        >>> info.level
        2
        >>> 0 <= info.progress <= 1
        True
    """
    level = level_for_xp(total_xp)
    level_start = xp_for_level(level)
    next_level_start = xp_for_level(level + 1)
    return LevelInfo(
        level=level,
        title=title_for_level(level),
        current_xp=total_xp,
        xp_into_level=total_xp - level_start,
        xp_for_next=max(0, next_level_start - total_xp),
        level_start_xp=level_start,
        next_level_xp=next_level_start,
    )


def did_level_up(xp_before: int, xp_after: int) -> bool:
    """判断从 xp_before 到 xp_after 是否升级。"""
    return level_for_xp(xp_after) > level_for_xp(xp_before)
