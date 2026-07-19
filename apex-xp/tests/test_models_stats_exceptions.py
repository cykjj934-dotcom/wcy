"""apex-xp: models.py / stats.py / exceptions.py 测试补齐。"""

from __future__ import annotations

from datetime import date
from typing import Iterator

import pytest
from apex_db import Database, migrate

from apex_xp import stats as xp_stats
from apex_xp.exceptions import InvalidLevelError, InvalidXPError, XPError
from apex_xp.models import DailyGoalStatus, LevelInfo, XPResult


# --------------------------------------------------------------------------- #
# exceptions
# --------------------------------------------------------------------------- #

def test_xp_error_hierarchy() -> None:
    assert issubclass(XPError, Exception)
    assert issubclass(InvalidXPError, XPError)
    assert issubclass(InvalidLevelError, XPError)


def test_invalid_xp_error_raisable() -> None:
    with pytest.raises(InvalidXPError):
        raise InvalidXPError("negative")
    with pytest.raises(XPError):
        raise InvalidXPError("negative")


def test_invalid_level_error_raisable() -> None:
    with pytest.raises(InvalidLevelError):
        raise InvalidLevelError("bad level")
    with pytest.raises(XPError):
        raise InvalidLevelError("bad level")


# --------------------------------------------------------------------------- #
# models
# --------------------------------------------------------------------------- #

def test_xpresult_defaults() -> None:
    r = XPResult(xp=10)
    assert r.xp == 10
    assert r.base == 0.0
    assert r.bonus_multiplier == 1.0
    assert r.anti_cheat_multiplier == 1.0
    assert r.breakdown == {}
    assert r.is_wrong is False


def test_xpresult_full() -> None:
    r = XPResult(
        xp=42,
        base=30.0,
        bonus_multiplier=1.2,
        anti_cheat_multiplier=0.9,
        breakdown={"base": 30.0},
        is_wrong=True,
    )
    assert r.xp == 42
    assert r.breakdown == {"base": 30.0}
    assert r.is_wrong is True


def test_level_info_progress() -> None:
    info = LevelInfo(
        level=2,
        title="学徒",
        current_xp=150,
        xp_into_level=50,
        xp_for_next=50,
        level_start_xp=100,
        next_level_xp=200,
    )
    assert info.level == 2
    assert info.title == "学徒"
    assert info.progress == 0.5


def test_level_info_progress_span_zero() -> None:
    info = LevelInfo(
        level=5,
        title="宗师",
        current_xp=1000,
        xp_into_level=0,
        xp_for_next=100,
        level_start_xp=1000,
        next_level_xp=1000,
    )
    assert info.progress == 1.0


def test_daily_goal_status() -> None:
    s = DailyGoalStatus(goal=100, earned=120, achieved=True, progress=1.0, bonus_awarded=20)
    assert s.goal == 100
    assert s.earned == 120
    assert s.achieved is True
    assert s.progress == 1.0
    assert s.bonus_awarded == 20


# --------------------------------------------------------------------------- #
# stats（需要 DB）
# --------------------------------------------------------------------------- #

@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


def test_award_xp_updates_total(db: Database) -> None:
    res = xp_stats.award_xp(db, 50)
    assert res["total_xp"] == 50
    assert res["today_xp"] == 50
    assert isinstance(res["level"], int)


def test_today_xp_after_award(db: Database) -> None:
    assert xp_stats.today_xp(db) == 0
    xp_stats.award_xp(db, 30)
    assert xp_stats.today_xp(db) == 30


def test_week_xp(db: Database) -> None:
    assert xp_stats.week_xp(db) == 0
    xp_stats.award_xp(db, 70)
    assert xp_stats.week_xp(db) == 70


def test_month_xp(db: Database) -> None:
    assert xp_stats.month_xp(db) == 0
    xp_stats.award_xp(db, 120)
    assert xp_stats.month_xp(db) == 120


def test_total_xp(db: Database) -> None:
    assert xp_stats.total_xp(db) == 0
    xp_stats.award_xp(db, 200)
    assert xp_stats.total_xp(db) == 200


def test_xp_trend_days_count_and_zero(db: Database) -> None:
    trend = xp_stats.xp_trend(db, days=3)
    assert len(trend) == 3
    assert all(xp == 0 for _, xp in trend)
    xp_stats.award_xp(db, 25, on_date=date.today())
    today_iso = date.today().isoformat()
    trend_today = dict(xp_stats.xp_trend(db, days=3))
    assert trend_today[today_iso] == 25


def test_summary_keys_and_initial(db: Database) -> None:
    s = xp_stats.summary(db)
    assert set(s) == {"today", "week", "month", "total", "level"}
    assert s["total"] == 0
    assert s["today"] == 0
    xp_stats.award_xp(db, 80)
    s2 = xp_stats.summary(db)
    assert s2["total"] == 80
    assert s2["today"] == 80
