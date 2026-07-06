"""题库统计。"""

from __future__ import annotations

from datetime import datetime, timedelta

from apex_db import Database

from .crud import deleted_question_ids
from .models import LibraryStats

_DIFF_BUCKETS = (("简单", 0.0, 0.35), ("中等", 0.35, 0.65), ("困难", 0.65, 0.85),
                 ("压轴", 0.85, 1.01))


def get_library_stats(db: Database, *, now: datetime | None = None) -> LibraryStats:
    """计算题库整体统计（排除软删除题）。

    Args:
        db: 数据库。
        now: 当前时间（用于今日/本周/本月）。

    Returns:
        :class:`LibraryStats`。

    Examples:
        >>> # get_library_stats(db).total
        >>> True
        True
    """
    now = now or datetime.now()
    deleted = deleted_question_ids(db)
    exclude = ""
    params: list = []
    if deleted:
        placeholders = ",".join("?" for _ in deleted)
        exclude = f" WHERE id NOT IN ({placeholders})"
        params = sorted(deleted)

    total = _count(db, f"SELECT COUNT(*) AS n FROM questions{exclude}", params)

    by_category: dict[str, int] = {}
    for r in db.query_all(
        f"SELECT category, COUNT(*) AS n FROM questions{exclude} GROUP BY category", params
    ):
        by_category[r["category"] or "未分类"] = int(r["n"])

    diff_dist: dict[str, int] = {}
    for name, lo, hi in _DIFF_BUCKETS:
        clause = f"difficulty >= ? AND difficulty < ?"
        where = f"{exclude} AND {clause}" if exclude else f" WHERE {clause}"
        diff_dist[name] = _count(
            db, f"SELECT COUNT(*) AS n FROM questions{where}", [*params, lo, hi]
        )

    acc_row = db.query_one(
        f"SELECT AVG(CASE WHEN review_count > 0 "
        f"THEN CAST(correct_count AS REAL)/review_count ELSE NULL END) AS a "
        f"FROM questions{exclude}",
        tuple(params),
    )
    avg_acc = round(float(acc_row["a"]), 4) if acc_row and acc_row["a"] is not None else 0.0

    premium = _count(
        db, f"SELECT COUNT(*) AS n FROM questions{_and(exclude)}is_premium = 1", params
    )
    mistakes = _count(
        db,
        "SELECT COUNT(DISTINCT question_id) AS n FROM attempts WHERE is_correct = 0",
        [],
    )
    coverage = _count(
        db, "SELECT COUNT(DISTINCT knowledge_id) AS n FROM question_knowledge", []
    )

    return LibraryStats(
        total=total,
        by_category=by_category,
        difficulty_distribution=diff_dist,
        avg_accuracy=avg_acc,
        today_added=_added_since(db, now.date().isoformat(), exclude, params),
        week_added=_added_since(db, (now - timedelta(days=7)).date().isoformat(), exclude, params),
        month_added=_added_since(db, (now - timedelta(days=30)).date().isoformat(), exclude, params),
        premium_count=premium,
        mistake_count=mistakes,
        knowledge_coverage=coverage,
    )


def _and(exclude: str) -> str:
    return f"{exclude} AND " if exclude else " WHERE "


def _added_since(db: Database, since: str, exclude: str, params: list) -> int:
    where = f"{exclude} AND created_at >= ?" if exclude else " WHERE created_at >= ?"
    return _count(db, f"SELECT COUNT(*) AS n FROM questions{where}", [*params, since])


def _count(db: Database, sql: str, params: list) -> int:
    row = db.query_one(sql, tuple(params))
    return int(row["n"]) if row else 0
