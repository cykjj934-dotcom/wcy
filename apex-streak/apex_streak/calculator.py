"""连胜计算：4 点跨天判定 + 有效学习日门槛。

判定规则（防「打卡刷连胜」）：当日至少完成 5 道题且获得 ≥50 XP 才算有效学习日。
跨天判定：凌晨 4 点前算前一天（熬夜党友好）。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from apex_db import Database

# 跨天判定的截止小时（凌晨 4 点）。
CUTOFF_HOUR = 4
# 有效学习日门槛：新手期较低，随使用逐步提高（防打卡刷连胜 + 鼓励深度学习）
MIN_QUESTIONS_BASE = 1    # 新手期（总答题 < 20）
MIN_QUESTIONS_ADVANCED = 5  # 进阶期
MIN_XP_BASE = 10          # 新手期
MIN_XP_ADVANCED = 50      # 进阶期

# 向后兼容：旧代码可能直接导入 MIN_QUESTIONS / MIN_XP
MIN_QUESTIONS = MIN_QUESTIONS_ADVANCED
MIN_XP = MIN_XP_ADVANCED


def effective_date(ts: datetime, *, cutoff_hour: int = CUTOFF_HOUR) -> date:
    """计算「学习日」：凌晨 cutoff_hour 之前算前一天。

    Examples:
        >>> effective_date(datetime(2026, 6, 21, 2, 30)).isoformat()
        '2026-06-20'
        >>> effective_date(datetime(2026, 6, 21, 10, 0)).isoformat()
        '2026-06-21'
    """
    d = ts.date()
    if ts.hour < cutoff_hour:
        d = d - timedelta(days=1)
    return d


def valid_study_days(
    db: Database, *, min_questions: int | None = None, min_xp: int | None = None
) -> set[date]:
    """返回所有「有效学习日」的日期集合。

    门槛根据用户总答题数动态调整：新手期门槛低，鼓励坚持；进阶期门槛高，防刷。
    当 user_stats 表无数据时（新用户/测试环境），默认使用进阶期门槛。
    只有当 user_stats 行存在且 total_questions < 20 时才降低门槛。
    """
    use_low_threshold = False
    try:
        # 检查 user_stats 是否有行
        has_row = db.query_all("SELECT 1 FROM user_stats LIMIT 1")
        if has_row:
            total_rows = db.query_all("SELECT COALESCE(SUM(total_questions), 0) AS t FROM user_stats")
            total_questions = int(total_rows[0]["t"]) if total_rows else 0
            use_low_threshold = total_questions < 20
    except Exception:
        pass  # 查询失败，保持默认的高级门槛

    if min_questions is None:
        min_questions = MIN_QUESTIONS_BASE if use_low_threshold else MIN_QUESTIONS_ADVANCED
    if min_xp is None:
        min_xp = MIN_XP_BASE if use_low_threshold else MIN_XP_ADVANCED

    rows = db.query_all(
        "SELECT date, questions_done, xp_earned FROM daily_records "
        "WHERE questions_done >= ? AND xp_earned >= ?",
        (min_questions, min_xp),
    )
    days: set[date] = set()
    for r in rows:
        try:
            days.add(date.fromisoformat(r["date"]))
        except (ValueError, TypeError):
            continue
    return days


def current_streak(
    db: Database, *, now: datetime | None = None, cutoff_hour: int = CUTOFF_HOUR,
    frozen_dates: set[str] | None = None,
) -> int:
    """计算当前连续学习天数。

    今日已达标则从今日往前数；今日未达标但昨日达标则从昨日往前数（尚未断）；
    冻结的日期视为已保住（不中断连胜）。

    Args:
        db: 数据库。
        now: 当前时间。
        cutoff_hour: 跨天判定小时。
        frozen_dates: 冻结日期 ISO 集合（视为有效）。

    Returns:
        当前连胜天数。
    """
    now = now or datetime.now()
    today = effective_date(now, cutoff_hour=cutoff_hour)
    valid = valid_study_days(db)
    if frozen_dates:
        for f in frozen_dates:
            try:
                valid.add(date.fromisoformat(f))
            except (ValueError, TypeError):
                continue

    if today in valid:
        anchor = today
    elif (today - timedelta(days=1)) in valid:
        anchor = today - timedelta(days=1)
    else:
        return 0

    streak = 0
    cursor = anchor
    while cursor in valid:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def longest_streak(db: Database) -> int:
    """计算历史最长连胜。"""
    valid = sorted(valid_study_days(db))
    if not valid:
        return 0
    longest = 1
    run = 1
    for prev, cur in zip(valid, valid[1:]):
        if cur - prev == timedelta(days=1):
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    return longest


def is_valid_study_day(
    questions_done: int, xp_earned: int,
    *, total_questions: int | None = None,
    min_questions: int | None = None, min_xp: int | None = None,
) -> bool:
    """判断某天是否达到有效学习日门槛。

    当 total_questions 为 None 时（向后兼容），使用进阶期门槛。
    """
    if min_questions is None:
        tq = total_questions if total_questions is not None else 999  # 默认高级
        min_questions = MIN_QUESTIONS_BASE if tq < 20 else MIN_QUESTIONS_ADVANCED
    if min_xp is None:
        tq = total_questions if total_questions is not None else 999
        min_xp = MIN_XP_BASE if tq < 20 else MIN_XP_ADVANCED
    return questions_done >= min_questions and xp_earned >= min_xp


def studied_today(db: Database, *, now: datetime | None = None, cutoff_hour: int = CUTOFF_HOUR) -> bool:
    """今日是否已达成有效学习日。"""
    now = now or datetime.now()
    return effective_date(now, cutoff_hour=cutoff_hour) in valid_study_days(db)
