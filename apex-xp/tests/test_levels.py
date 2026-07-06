"""等级系统、每日目标、XP 统计测试。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Iterator

import pytest

from apex_db import Database, migrate
from apex_xp import (
    InvalidLevelError,
    award_goal_bonus,
    award_xp,
    daily_goal_status,
    did_level_up,
    level_for_xp,
    level_info,
    summary,
    title_for_level,
    week_xp,
    xp_for_level,
    xp_trend,
)


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


# ---- 等级 ----


def test_level_for_xp() -> None:
    assert level_for_xp(0) == 1
    assert level_for_xp(99) == 1
    assert level_for_xp(100) == 2
    assert level_for_xp(400) == 3
    assert level_for_xp(900) == 4


def test_xp_for_level() -> None:
    assert xp_for_level(1) == 0
    assert xp_for_level(2) == 100
    assert xp_for_level(3) == 400
    assert xp_for_level(11) == 10000


def test_level_xp_roundtrip() -> None:
    for lvl in range(1, 20):
        assert level_for_xp(xp_for_level(lvl)) == lvl


def test_titles() -> None:
    assert title_for_level(5) == "初学者"
    assert title_for_level(15) == "入门者"
    assert title_for_level(25) == "进阶者"
    assert title_for_level(40) == "精通者"
    assert title_for_level(70) == "大师"
    assert title_for_level(90) == "宗师"
    assert title_for_level(150) == "传说"


def test_level_info() -> None:
    info = level_info(250)
    assert info.level == 2
    assert info.title == "初学者"
    assert info.level_start_xp == 100
    assert info.next_level_xp == 400
    assert info.xp_into_level == 150
    assert info.xp_for_next == 150
    assert 0 < info.progress < 1


def test_did_level_up() -> None:
    assert did_level_up(90, 110) is True  # 跨过 100
    assert did_level_up(110, 150) is False


def test_invalid_level() -> None:
    with pytest.raises(InvalidLevelError):
        level_for_xp(-1)
    with pytest.raises(InvalidLevelError):
        xp_for_level(0)


# ---- 每日目标 ----


def test_daily_goal_status() -> None:
    s = daily_goal_status(120, 100)
    assert s.achieved is True
    assert s.progress == 1.0
    partial = daily_goal_status(50, 100)
    assert partial.achieved is False
    assert partial.progress == 0.5


def test_award_goal_bonus() -> None:
    assert award_goal_bonus(120, 100) == 20
    assert award_goal_bonus(50, 100) == 0
    assert award_goal_bonus(120, 100, already_awarded=True) == 0


# ---- XP 统计 ----


def test_award_and_query_xp(db: Database) -> None:
    today = date(2026, 6, 21)
    result = award_xp(db, 150, on_date=today)
    assert result["total_xp"] == 150
    assert result["level"] == 2
    assert result["today_xp"] == 150


def test_xp_accumulates(db: Database) -> None:
    today = date(2026, 6, 21)
    award_xp(db, 100, on_date=today)
    result = award_xp(db, 50, on_date=today)
    assert result["total_xp"] == 150
    assert result["today_xp"] == 150  # 同日累加


def test_week_and_month_xp(db: Database) -> None:
    ref = date(2026, 6, 21)
    award_xp(db, 100, on_date=ref)
    award_xp(db, 50, on_date=ref - timedelta(days=3))
    award_xp(db, 30, on_date=ref - timedelta(days=10))  # 超出一周
    assert week_xp(db, ref_date=ref) == 150  # 100 + 50
    # 6 月全部
    from apex_xp import month_xp

    assert month_xp(db, ref_date=ref) == 180


def test_xp_trend(db: Database) -> None:
    ref = date(2026, 6, 21)
    award_xp(db, 100, on_date=ref)
    award_xp(db, 50, on_date=ref - timedelta(days=2))
    trend = xp_trend(db, days=7, ref_date=ref)
    assert len(trend) == 7
    assert trend[-1] == (ref.isoformat(), 100)
    # 缺失日补 0
    assert trend[-2] == ((ref - timedelta(days=1)).isoformat(), 0)


def test_summary(db: Database) -> None:
    ref = date(2026, 6, 21)
    award_xp(db, 250, on_date=ref)
    s = summary(db, ref_date=ref)
    assert s["today"] == 250
    assert s["total"] == 250
    assert s["level"] == 2
