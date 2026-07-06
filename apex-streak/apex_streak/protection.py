"""连胜保护：免费修复、XP 修复、冻结卡。

所有函数对传入的 :class:`ProtectionState` 原地操作并返回结果，状态的持久化
由调用方负责（例如存入 system_config）。
"""

from __future__ import annotations

from datetime import date

from .exceptions import ProtectionError
from .models import ProtectionState

# 每月免费修复次数。
FREE_REPAIRS_PER_MONTH = 1
# 每月冻结次数。
FREEZES_PER_MONTH = 2
# XP 修复单价（每天）。
XP_REPAIR_COST_PER_DAY = 100


def can_free_repair(state: ProtectionState) -> bool:
    """是否还有免费修复机会。"""
    return state.free_repairs_used < FREE_REPAIRS_PER_MONTH


def use_free_repair(state: ProtectionState) -> bool:
    """使用一次免费修复；成功返回 True，已用尽返回 False。"""
    if not can_free_repair(state):
        return False
    state.free_repairs_used += 1
    return True


def xp_repair_cost(days: int) -> int:
    """修复 N 天连胜所需的 XP。"""
    if days < 0:
        raise ProtectionError("修复天数不能为负。")
    return days * XP_REPAIR_COST_PER_DAY


def use_xp_repair(days: int, available_xp: int) -> int:
    """用 XP 修复连胜，返回消耗的 XP。

    Args:
        days: 要修复的天数。
        available_xp: 当前可用 XP。

    Returns:
        消耗的 XP。

    Raises:
        ProtectionError: XP 不足。

    Examples:
        >>> use_xp_repair(1, 500)
        100
    """
    cost = xp_repair_cost(days)
    if cost > available_xp:
        raise ProtectionError(
            f"XP 不足：修复 {days} 天需 {cost} XP，仅有 {available_xp}。\n"
            f"修复建议：先多做题攒 XP，或使用免费/冻结机会。"
        )
    return cost


def can_freeze(state: ProtectionState) -> bool:
    """本月是否还能冻结。"""
    return state.freezes_used < FREEZES_PER_MONTH


def use_freeze(state: ProtectionState, target_date: date) -> bool:
    """冻结某一天（提前保住连胜）。成功返回 True，次数用尽返回 False。"""
    iso = target_date.isoformat()
    if iso in state.frozen_dates:
        return True  # 已冻结，幂等
    if not can_freeze(state):
        return False
    state.freezes_used += 1
    state.frozen_dates.add(iso)
    return True


def protection_summary(state: ProtectionState) -> dict[str, object]:
    """保护机会概览。"""
    return {
        "free_repairs_left": FREE_REPAIRS_PER_MONTH - state.free_repairs_used,
        "freezes_left": FREEZES_PER_MONTH - state.freezes_used,
        "frozen_dates": sorted(state.frozen_dates),
        "xp_repair_cost_per_day": XP_REPAIR_COST_PER_DAY,
    }
