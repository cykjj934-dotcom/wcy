"""月复盘。

每月生成：月度学习趋势、知识体系进展、薄弱点变化追踪、方法论沉淀、下月目标。
结果持久化到 ``reviews`` 表（review_type='monthly'）。
"""

from __future__ import annotations

from datetime import timedelta

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Review
from apex_deepseek import DeepSeekClient
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .methodology import extract_period_methodology
from .mistake_book import compute_mastery_changes, generate_handbook, render_handbook_markdown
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


def _weekly_trend(db: Database, period: Period) -> list[TrendPoint]:
    """把月份切成若干 7 天桶，统计每段的正确率趋势。"""
    points: list[TrendPoint] = []
    bucket_start = period.start
    index = 1
    while bucket_start <= period.end:
        bucket_end = min(bucket_start + timedelta(days=6), period.end)
        bucket = Period(PeriodType.WEEKLY, bucket_start, bucket_end, f"第{index}周")
        attempts = period_attempts(db, bucket)
        correct = sum(1 for a in attempts if a.is_correct)
        accuracy = round(correct / len(attempts), 4) if attempts else 0.0
        points.append(TrendPoint(label=f"第{index}周", accuracy=accuracy, count=len(attempts)))
        bucket_start = bucket_end + timedelta(days=1)
        index += 1
    return points


def generate_monthly_review(
    db: Database,
    year: int,
    month: int,
    *,
    client: DeepSeekClient | None = None,
    persist: bool = True,
) -> ReviewResult:
    """生成某月复盘。

    Args:
        db: 数据库。
        year: 年份。
        month: 月份 1-12。
        client: 可选 DeepSeek 客户端。
        persist: 是否持久化并更新月度快照。

    Returns:
        :class:`ReviewResult`。

    Raises:
        InvalidPeriodError: 月份越界。
    """
    period = Period.for_month(year, month)
    prev = load_snapshot(db, PeriodType.MONTHLY)
    curr = mastery_snapshot(db)

    overview = compute_overview(db, period)
    trend = _weekly_trend(db, period)
    mastery_changes = compute_mastery_changes(db, prev, curr) if prev else []
    methodology = extract_period_methodology(db, period, client=client)
    pushes = push_for_weak_points(db, top=8)
    handbook = generate_handbook(
        db, period, client=client, prev_snapshot=prev, curr_snapshot=curr
    )

    next_focus = [
        f"下月主攻薄弱点：{p.name}" for p in pushes[:3]
    ] or ["保持节奏，拓展知识广度"]

    result = ReviewResult(
        period=period,
        title=f"{period.label}月度复盘",
        overview=overview,
        weak_points=pushes,
        mastery_changes=mastery_changes,
        methodology=methodology,
        next_focus=next_focus,
        handbook=handbook,
        trend=trend,
    )
    result.content_markdown = render_handbook_markdown(handbook)

    if persist:
        result.review_id = persist_review(db, result, "monthly")
        save_snapshot(db, PeriodType.MONTHLY, curr)
        _logger.info("月复盘已生成：%s（id=%s）", period.label, result.review_id)
    return result


def get_monthly_history(db: Database, *, limit: int | None = None) -> list[Review]:
    """月复盘历史（最近在前）。"""
    return reviews_crud.list_by_type(db, "monthly", limit=limit)


def latest_monthly(db: Database) -> Review | None:
    """最近一次月复盘。"""
    return reviews_crud.latest(db, "monthly")


def submit_monthly_job(db: Database, year: int, month: int) -> str:
    """把月复盘生成提交到 apex-jobqueue 异步执行，返回 job_id。"""

    def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
        if progress_callback:
            progress_callback(30, "汇总本月数据...")
        result = generate_monthly_review(db, year, month)
        if progress_callback:
            progress_callback(100, "完成")
        return {"review_id": result.review_id, "label": result.period.label,
                "total": result.overview.total}

    return submit_job("monthly_review", _task)
