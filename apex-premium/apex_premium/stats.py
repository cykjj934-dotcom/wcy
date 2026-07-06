"""好题统计。"""

from __future__ import annotations

from datetime import datetime, timedelta

from apex_db import Database

from .analysis import has_analysis
from .manager import PremiumManager
from .models import PremiumStats


def get_premium_stats(db: Database, *, now: datetime | None = None) -> PremiumStats:
    """好题整体统计。

    Args:
        db: 数据库。
        now: 当前时间（用于本周/本月新增）。

    Returns:
        :class:`PremiumStats`。
    """
    now = now or datetime.now()
    mgr = PremiumManager(db)
    rows = db.query_all(
        "SELECT id, category, created_at FROM questions WHERE is_premium = 1"
    )
    by_type: dict[str, int] = {}
    by_category: dict[str, int] = {}
    ratings: list[int] = []
    analyzed = 0
    week_added = month_added = 0
    week_cut = (now - timedelta(days=7)).isoformat(timespec="seconds")
    month_cut = (now - timedelta(days=30)).isoformat(timespec="seconds")

    for r in rows:
        qid = int(r["id"])
        cat = r["category"] or "未分类"
        by_category[cat] = by_category.get(cat, 0) + 1
        for t in mgr.get_types(qid):
            by_type[t.value] = by_type.get(t.value, 0) + 1
        rating = mgr.get_rating(qid)
        if rating:
            ratings.append(rating)
        if has_analysis(db, qid):
            analyzed += 1
        created = r["created_at"] or ""
        if created >= week_cut:
            week_added += 1
        if created >= month_cut:
            month_added += 1

    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else 0.0
    return PremiumStats(
        total=len(rows),
        by_type=by_type,
        by_category=by_category,
        week_added=week_added,
        month_added=month_added,
        analyzed_count=analyzed,
        avg_rating=avg_rating,
    )
