"""连胜保护、奖励、提醒测试。"""

from __future__ import annotations

from datetime import date, datetime

import pytest

from apex_streak import (
    ProtectionError,
    ProtectionState,
    can_free_repair,
    can_freeze,
    milestone_progress_reminder,
    milestone_reward,
    near_record_reminder,
    next_milestone,
    protection_summary,
    streak_reminder,
    use_free_repair,
    use_freeze,
    use_xp_repair,
    xp_repair_cost,
)


# ---- 奖励 ----


def test_milestone_reward() -> None:
    assert milestone_reward(7) == 50
    assert milestone_reward(30) == 200
    assert milestone_reward(100) == 1000
    assert milestone_reward(365) == 5000
    assert milestone_reward(50) == 0


def test_next_milestone() -> None:
    assert next_milestone(3) == (7, 50)
    assert next_milestone(50) == (100, 1000)
    assert next_milestone(400) is None


# ---- 保护 ----


def test_free_repair() -> None:
    state = ProtectionState()
    assert can_free_repair(state) is True
    assert use_free_repair(state) is True
    assert can_free_repair(state) is False  # 每月仅 1 次
    assert use_free_repair(state) is False


def test_xp_repair_cost() -> None:
    assert xp_repair_cost(1) == 100
    assert xp_repair_cost(3) == 300


def test_xp_repair_success() -> None:
    assert use_xp_repair(2, available_xp=500) == 200


def test_xp_repair_insufficient() -> None:
    with pytest.raises(ProtectionError):
        use_xp_repair(5, available_xp=100)


def test_xp_repair_negative_days() -> None:
    with pytest.raises(ProtectionError):
        xp_repair_cost(-1)


def test_freeze() -> None:
    state = ProtectionState()
    d1, d2, d3 = date(2026, 6, 21), date(2026, 6, 22), date(2026, 6, 23)
    assert use_freeze(state, d1) is True
    assert use_freeze(state, d2) is True
    assert can_freeze(state) is False  # 每月 2 次
    assert use_freeze(state, d3) is False
    assert d1.isoformat() in state.frozen_dates


def test_freeze_idempotent() -> None:
    state = ProtectionState()
    d = date(2026, 6, 21)
    assert use_freeze(state, d) is True
    assert use_freeze(state, d) is True  # 已冻结，幂等，不再消耗
    assert state.freezes_used == 1


def test_protection_summary() -> None:
    state = ProtectionState()
    use_free_repair(state)
    summary = protection_summary(state)
    assert summary["free_repairs_left"] == 0
    assert summary["freezes_left"] == 2


def test_reset_month() -> None:
    state = ProtectionState(free_repairs_used=1, freezes_used=2)
    state.frozen_dates.add("2026-06-21")
    state.reset_month()
    assert state.free_repairs_used == 0
    assert state.freezes_used == 0
    assert not state.frozen_dates


# ---- 提醒 ----


def test_streak_reminder_evening() -> None:
    msg = streak_reminder(
        studied_today=False, current_streak=10, now=datetime(2026, 6, 21, 21, 0)
    )
    assert msg is not None and "10 天" in msg


def test_no_reminder_if_studied() -> None:
    assert streak_reminder(
        studied_today=True, current_streak=10, now=datetime(2026, 6, 21, 21, 0)
    ) is None


def test_no_reminder_morning() -> None:
    assert streak_reminder(
        studied_today=False, current_streak=10, now=datetime(2026, 6, 21, 9, 0)
    ) is None


def test_near_record_reminder() -> None:
    assert near_record_reminder(9, 10) is not None
    assert near_record_reminder(5, 10) is None


def test_milestone_progress_reminder() -> None:
    assert milestone_progress_reminder(5) is not None  # 距 7 天还差 2
    assert milestone_progress_reminder(1) is None  # 距 7 天还差 6
    assert milestone_progress_reminder(400) is None  # 无更高里程碑
