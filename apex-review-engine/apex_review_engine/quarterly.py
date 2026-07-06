"""季度复盘。

大阶段总结：知识体系完整性评估、学习方法优化建议、长期目标调整。
结果持久化到 ``reviews`` 表（review_type='quarterly'）。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Review
from apex_deepseek import DeepSeekClient
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .methodology import extract_period_methodology
from .mistake_book import compute_mastery_changes, render_handbook_markdown
from .mistake_book import generate_handbook
from .models import Period, PeriodType, ReviewResult, TrendPoint
from .statistics import (
    compute_overview,
    load_snapshot,
    mastery_snapshot,
    period_attempts,
    persist_review,
    save_snapshot,
)
from .weak_point import push_for_weak_points

_logger = get_logger("apex.review_engine")

COMPLETE_THRESHOLD = 0.70


def _completeness(snapshot: dict[int, float]) -> float:
    """知识体系完整性：掌握度达标（≥70%）的知识点占比。"""
    if not snapshot:
        return 0.0
    mastered = sum(1 for v in snapshot.values() if v >= COMPLETE_THRESHOLD)
    return round(mastered / len(snapshot), 4)


def _monthly_trend(db: Database, period: Period) -> list[TrendPoint]:
    """季度内各月的正确率趋势。"""
    points: list[TrendPoint] = []
    year = period.start.year
    for offset in range(3):
        month = period.start.month + offset
        sub = Period.for_month(year, month)
        attempts = period_attempts(db, sub)
        correct = sum(1 for a in attempts if a.is_correct)
        accuracy = round(correct / len(attempts), 4) if attempts else 0.0
        points.append(TrendPoint(label=f"{month}月", accuracy=accuracy, count=len(attempts)))
    return points


def generate_quarterly_review(
    db: Database,
    year: int,
    quarter: int,
    *,
    client: DeepSeekClient | None = None,
    persist: bool = True,
) -> ReviewResult:
    """生成某季度复盘。

    Args:
        db: 数据库。
        year: 年份。
        quarter: 季度 1-4。
        client: 可选 DeepSeek 客户端。
        persist: 是否持久化并更新季度快照。

    Returns:
        :class:`ReviewResult`。

    Raises:
        InvalidPeriodError: 季度越界。
    """
    period = Period.for_quarter(year, quarter)
    prev = load_snapshot(db, PeriodType.QUARTERLY)
    curr = mastery_snapshot(db)

    overview = compute_overview(db, period)
    completeness = _completeness(curr)
    trend = _monthly_trend(db, period)
    mastery_changes = compute_mastery_changes(db, prev, curr) if prev else []
    methodology = extract_period_methodology(db, period, client=client)
    pushes = push_for_weak_points(db, top=10)
    handbook = generate_handbook(
        db, period, client=client, prev_snapshot=prev, curr_snapshot=curr
    )

    next_focus = [
        f"知识体系完整性 {completeness:.0%}，长期目标：补齐薄弱章节",
        *[f"重点突破：{p.name}" for p in pushes[:2]],
    ]

    result = ReviewResult(
        period=period,
        title=f"{period.label}季度复盘",
        overview=overview,
        weak_points=pushes,
        mastery_changes=mastery_changes,
        methodology=methodology,
        next_focus=next_focus,
        handbook=handbook,
        trend=trend,
    )
    header = (
        f"📚 {period.label}季度复盘\n"
        f"知识体系完整性：{completeness:.0%}（{sum(1 for v in curr.values() if v >= COMPLETE_THRESHOLD)}/"
        f"{len(curr)} 个知识点达标）\n\n"
    )
    result.content_markdown = header + render_handbook_markdown(handbook)

    if persist:
        result.review_id = persist_review(db, result, "quarterly")
        save_snapshot(db, PeriodType.QUARTERLY, curr)
        _logger.info("季度复盘已生成：%s（id=%s）", period.label, result.review_id)
    return result


def get_quarterly_history(db: Database, *, limit: int | None = None) -> list[Review]:
    """季度复盘历史（最近在前）。"""
    return reviews_crud.list_by_type(db, "quarterly", limit=limit)


def submit_quarterly_job(db: Database, year: int, quarter: int) -> str:
    """把季度复盘生成提交到 apex-jobqueue 异步执行，返回 job_id。"""

    def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
        if progress_callback:
            progress_callback(30, "汇总本季度数据...")
        result = generate_quarterly_review(db, year, quarter)
        if progress_callback:
            progress_callback(100, "完成")
        return {"review_id": result.review_id, "label": result.period.label}

    return submit_job("quarterly_review", _task)
