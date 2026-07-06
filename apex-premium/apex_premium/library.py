"""好题典藏库：筛选、分页、详情。"""

from __future__ import annotations

from dataclasses import dataclass

from apex_db import Database
from apex_db.crud import questions as questions_crud

from .analysis import get_analysis, has_analysis
from .exceptions import AnalysisNotFoundError
from .manager import PremiumManager
from .models import PremiumAnalysis, PremiumEntry, PremiumFilter


@dataclass(slots=True)
class PremiumDetail:
    """好题详情。"""

    entry: PremiumEntry
    analysis: PremiumAnalysis | None


def _to_entry(db: Database, mgr: PremiumManager, qid: int) -> PremiumEntry | None:
    q = questions_crud.get(db, qid)
    if q is None or not q.is_premium:
        return None
    return PremiumEntry(
        question_id=qid,
        content=q.content,
        category=q.category,
        difficulty=q.difficulty,
        quality_score=q.quality_score,
        rating=mgr.get_rating(qid),
        premium_types=mgr.get_types(qid),
        has_analysis=has_analysis(db, qid),
    )


def get_premium_library(
    db: Database,
    *,
    filter: PremiumFilter | None = None,
    page: int = 1,
    page_size: int = 20,
) -> list[PremiumEntry]:
    """获取好题典藏库（筛选 + 分页，按评分降序）。

    Args:
        db: 数据库。
        filter: 筛选条件。
        page: 页码。
        page_size: 每页数量。

    Returns:
        :class:`PremiumEntry` 列表。
    """
    mgr = PremiumManager(db)
    rows = db.query_all("SELECT id FROM questions WHERE is_premium = 1 ORDER BY id")
    entries: list[PremiumEntry] = []
    for r in rows:
        entry = _to_entry(db, mgr, int(r["id"]))
        if entry and _match(entry, filter):
            entries.append(entry)

    if filter and filter.collection is not None:
        in_col = set(mgr.list_collection(filter.collection))
        entries = [e for e in entries if e.question_id in in_col]

    entries.sort(key=lambda e: (e.rating, e.quality_score), reverse=True)
    start = (max(1, page) - 1) * page_size
    return entries[start : start + page_size]


def _match(entry: PremiumEntry, flt: PremiumFilter | None) -> bool:
    if flt is None:
        return True
    if flt.premium_type and flt.premium_type not in entry.premium_types:
        return False
    if flt.category and entry.category != flt.category:
        return False
    if flt.min_difficulty is not None and entry.difficulty < flt.min_difficulty:
        return False
    if flt.min_rating is not None and entry.rating < flt.min_rating:
        return False
    return True


def get_premium_detail(db: Database, question_id: int) -> PremiumDetail:
    """好题详情（含深度分析，若有）。"""
    mgr = PremiumManager(db)
    entry = _to_entry(db, mgr, question_id)
    if entry is None:
        from .exceptions import NotPremiumError

        raise NotPremiumError(f"题目 {question_id} 不是好题。")
    try:
        analysis = get_analysis(db, question_id)
    except AnalysisNotFoundError:
        analysis = None
    return PremiumDetail(entry=entry, analysis=analysis)
