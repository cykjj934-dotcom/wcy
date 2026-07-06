"""连胜计算测试。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from apex_db import Database
from apex_streak import (
    current_streak,
    effective_date,
    get_streak_info,
    is_valid_study_day,
    longest_streak,
    streak_title,
    studied_today,
)


def test_effective_date_cutoff() -> None:
    # 凌晨 2 点算前一天
    assert effective_date(datetime(2026, 6, 21, 2, 30)) == date(2026, 6, 20)
    # 凌晨 4 点及以后算当天
    assert effective_date(datetime(2026, 6, 21, 4, 0)) == date(2026, 6, 21)
    assert effective_date(datetime(2026, 6, 21, 10, 0)) == date(2026, 6, 21)


def test_is_valid_study_day() -> None:
    assert is_valid_study_day(5, 50) is True
    assert is_valid_study_day(4, 100) is False  # 题数不够
    assert is_valid_study_day(10, 49) is False  # XP 不够


def test_current_streak_consecutive(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    for i in range(5):
        add_day(today - timedelta(days=i))
    now = datetime(2026, 6, 21, 12, 0)
    assert current_streak(db, now=now) == 5


def test_current_streak_broken(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    add_day(today)
    add_day(today - timedelta(days=1))
    add_day(today - timedelta(days=3))  # 缺第 2 天
    now = datetime(2026, 6, 21, 12, 0)
    assert current_streak(db, now=now) == 2


def test_current_streak_today_not_done_but_yesterday(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    add_day(today - timedelta(days=1))
    add_day(today - timedelta(days=2))
    now = datetime(2026, 6, 21, 12, 0)
    # 今天还没学，但昨天学了 -> 连胜未断（2 天）
    assert current_streak(db, now=now) == 2


def test_current_streak_zero_when_broken(db: Database, add_day) -> None:
    add_day(date(2026, 6, 18))  # 3 天前，今天和昨天都没学
    now = datetime(2026, 6, 21, 12, 0)
    assert current_streak(db, now=now) == 0


def test_invalid_day_does_not_count(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    add_day(today, questions=2, xp=20)  # 不达标
    now = datetime(2026, 6, 21, 12, 0)
    assert current_streak(db, now=now) == 0


def test_frozen_date_keeps_streak(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    add_day(today)
    add_day(today - timedelta(days=2))  # 缺昨天
    now = datetime(2026, 6, 21, 12, 0)
    # 无冻结：连胜断为 1
    assert current_streak(db, now=now) == 1
    # 冻结昨天：连胜接上 = 3
    frozen = {(today - timedelta(days=1)).isoformat()}
    assert current_streak(db, now=now, frozen_dates=frozen) == 3


def test_longest_streak(db: Database, add_day) -> None:
    base = date(2026, 1, 1)
    # 一段 3 连，一段 5 连
    for i in range(3):
        add_day(base + timedelta(days=i))
    for i in range(10, 15):
        add_day(base + timedelta(days=i))
    assert longest_streak(db) == 5


def test_longest_streak_empty(db: Database) -> None:
    assert longest_streak(db) == 0


def test_studied_today(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    now = datetime(2026, 6, 21, 12, 0)
    assert studied_today(db, now=now) is False
    add_day(today)
    assert studied_today(db, now=now) is True


def test_get_streak_info(db: Database, add_day) -> None:
    today = date(2026, 6, 21)
    for i in range(7):
        add_day(today - timedelta(days=i))
    now = datetime(2026, 6, 21, 12, 0)
    info = get_streak_info(db, now=now)
    assert info.current == 7
    assert info.longest >= 7
    assert info.title == "坚持者"
    assert info.at_risk is False  # 今天已学


def test_streak_title() -> None:
    assert streak_title(3) == "新手"
    assert streak_title(7) == "坚持者"
    assert streak_title(30) == "习惯养成"
    assert streak_title(100) == "自律达人"
    assert streak_title(365) == "年度传奇"
