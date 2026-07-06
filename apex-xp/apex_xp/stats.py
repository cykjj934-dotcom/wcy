"""XP 统计：今日/本周/本月/总 XP、趋势，以及 XP 入账。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from apex_db import Database
from apex_db.crud import gamify
from apex_db.models import DailyRecord

from .levels import level_for_xp


def _today() -> date:
    return datetime.now().date()


def award_xp(
    db: Database, amount: int, *, on_date: date | None = None, questions: int = 1
) -> dict[str, int]:
    """给用户入账 XP，同时更新总 XP/等级与当日记录。

    Args:
        db: 数据库。
        amount: 获得的 XP。
        on_date: 入账日期，默认今天。
        questions: 本次涉及题目数（计入当日做题数）。

    Returns:
        ``{"total_xp", "level", "today_xp"}``。

    Examples:
        >>> # award_xp(db, 50)
        >>> True
        True
    """
    on_date = on_date or _today()
    gamify.add_xp(db, amount)
    gamify.upsert_daily(db, DailyRecord(
        date=on_date.isoformat(), xp_earned=amount, questions_done=questions
    ))
    stats = gamify.get_stats(db)
    return {
        "total_xp": stats.total_xp,
        "level": level_for_xp(stats.total_xp),
        "today_xp": today_xp(db, on_date=on_date),
    }


def today_xp(db: Database, *, on_date: date | None = None) -> int:
    """今日获得 XP（来自当日记录）。"""
    rec = gamify.get_daily(db, (on_date or _today()).isoformat())
    return rec.xp_earned if rec else 0


def week_xp(db: Database, *, ref_date: date | None = None) -> int:
    """最近 7 天（含今天）获得 XP。"""
    ref = ref_date or _today()
    start = ref - timedelta(days=6)
    return _sum_between(db, start, ref)


def month_xp(db: Database, *, ref_date: date | None = None) -> int:
    """本自然月获得 XP。"""
    ref = ref_date or _today()
    prefix = f"{ref.year:04d}-{ref.month:02d}-"
    rows = db.query_all(
        "SELECT COALESCE(SUM(xp_earned), 0) AS s FROM daily_records WHERE date LIKE ?",
        (prefix + "%",),
    )
    return int(rows[0]["s"]) if rows else 0


def total_xp(db: Database) -> int:
    """总 XP。"""
    return gamify.get_stats(db).total_xp


def xp_trend(db: Database, *, days: int = 30, ref_date: date | None = None) -> list[tuple[str, int]]:
    """最近 N 天的每日 XP 趋势 ``[(日期, xp), ...]``（缺失日补 0）。"""
    ref = ref_date or _today()
    records = {r.date: r.xp_earned for r in gamify.list_daily(db, limit=400)}
    trend: list[tuple[str, int]] = []
    for i in range(days - 1, -1, -1):
        d = (ref - timedelta(days=i)).isoformat()
        trend.append((d, records.get(d, 0)))
    return trend


def summary(db: Database, *, ref_date: date | None = None) -> dict[str, int]:
    """XP 概要：今日/本周/本月/总 + 等级。"""
    total = total_xp(db)
    return {
        "today": today_xp(db, on_date=ref_date),
        "week": week_xp(db, ref_date=ref_date),
        "month": month_xp(db, ref_date=ref_date),
        "total": total,
        "level": level_for_xp(total),
    }


def _sum_between(db: Database, start: date, end: date) -> int:
    rows = db.query_all(
        "SELECT COALESCE(SUM(xp_earned), 0) AS s FROM daily_records "
        "WHERE date >= ? AND date <= ?",
        (start.isoformat(), end.isoformat()),
    )
    return int(rows[0]["s"]) if rows else 0
