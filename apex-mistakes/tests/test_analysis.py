"""错题分析测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

from apex_db import Database
from apex_mistakes import (
    get_weak_points,
    high_frequency_mistakes,
    mistake_stats,
)


def test_mistake_stats(mistakes_db: Database) -> None:
    now = datetime(2026, 6, 30, 12, 0)
    stats = mistake_stats(mistakes_db, now=now)
    assert stats.total == 3
    assert "导数" in stats.by_category
    assert "概念错误" in stats.by_error_type
    assert "审题错误" in stats.by_error_type
    assert stats.mastered_count == 1  # q2 已掌握


def test_mistake_stats_high_frequency(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    stats = mistake_stats(mistakes_db)
    assert ids["q1"] in stats.high_frequency  # 错 3 次


def test_mastery_rate(mistakes_db: Database) -> None:
    stats = mistake_stats(mistakes_db)
    assert stats.mastery_rate == round(1 / 3, 4)


def test_get_weak_points(mistakes_db: Database) -> None:
    weak = get_weak_points(mistakes_db)
    assert weak
    # 导数运算知识点关联 q1(错3),q2 → 有错题
    deriv = next((w for w in weak if w.name == "导数运算"), None)
    assert deriv is not None
    assert deriv.mistake_count >= 1
    assert 0 <= deriv.accuracy <= 1
    assert deriv.suggestion


def test_high_frequency_mistakes(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    hf = high_frequency_mistakes(mistakes_db)
    assert ids["q1"] in hf
    assert ids["q3"] not in hf  # 只错 1 次


def test_week_month_added(mistakes_db: Database) -> None:
    # base 是 2026-06-01，用 6-05 作为 now：一周内
    now = datetime(2026, 6, 5, 12, 0)
    stats = mistake_stats(mistakes_db, now=now)
    assert stats.week_added >= 1
    assert stats.month_added >= stats.week_added


def test_empty_analysis(db: Database) -> None:
    stats = mistake_stats(db)
    assert stats.total == 0
    assert stats.mastery_rate == 0.0
    assert get_weak_points(db) == []
