"""周复盘。

每周生成：错题统计与分类、高频错误、知识点掌握度变化、下周建议、个人避坑手册。
结果持久化到 ``reviews`` 表（review_type='weekly'）。
"""

from __future__ import annotations

from datetime import date

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Review
from apex_deepseek import DeepSeekClient
from apex_feynman import FeynmanRecorder
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .mistake_book import generate_handbook, render_handbook_markdown
from .models import Period, PeriodType, ReviewResult
from .statistics import load_snapshot, mastery_snapshot, persist_review, save_snapshot
from .weak_point import push_for_weak_points

_logger = get_logger("apex.review_engine")


def generate_weekly_review(
    db: Database,
    *,
    reference_date: date | None = None,
    client: DeepSeekClient | None = None,
    recorder: FeynmanRecorder | None = None,
    persist: bool = True,
) -> ReviewResult:
    """生成本周复盘。

    Args:
        db: 数据库。
        reference_date: 参考日期（决定是哪一周）；缺省今天。
        client: 可选 DeepSeek 客户端。
        recorder: 可选费曼记录器。
        persist: 是否持久化到 reviews 表并更新掌握度快照。

    Returns:
        :class:`ReviewResult`。
    """
    ref = reference_date or date.today()
    period = Period.for_week(ref)
    prev = load_snapshot(db, PeriodType.WEEKLY)
    curr = mastery_snapshot(db)

    handbook = generate_handbook(
        db, period, client=client, recorder=recorder,
        prev_snapshot=prev, curr_snapshot=curr,
    )
    pushes = push_for_weak_points(db, top=5)

    result = ReviewResult(
        period=period,
        title=f"{period.label}复盘",
        overview=handbook.overview,
        weak_points=pushes,
        mastery_changes=handbook.mastery_changes,
        methodology=handbook.methodology,
        next_focus=handbook.next_focus,
        handbook=handbook,
    )
    result.content_markdown = render_handbook_markdown(handbook)

    if persist:
        result.review_id = persist_review(db, result, "weekly")
        save_snapshot(db, PeriodType.WEEKLY, curr)
        _logger.info("周复盘已生成：%s（id=%s）", period.label, result.review_id)
    return result


def get_weekly_history(db: Database, *, limit: int | None = None) -> list[Review]:
    """周复盘历史（最近在前）。"""
    return reviews_crud.list_by_type(db, "weekly", limit=limit)


def latest_weekly(db: Database) -> Review | None:
    """最近一次周复盘。"""
    return reviews_crud.latest(db, "weekly")


def submit_weekly_job(db: Database, *, reference_date: date | None = None) -> str:
    """把周复盘生成提交到 apex-jobqueue 异步执行，返回 job_id。"""

    def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
        if progress_callback:
            progress_callback(30, "汇总本周数据、生成避坑手册...")
        result = generate_weekly_review(db, reference_date=reference_date)
        if progress_callback:
            progress_callback(100, "完成")
        return {"review_id": result.review_id, "label": result.period.label,
                "total": result.overview.total, "accuracy": result.overview.accuracy}

    return submit_job("weekly_review", _task)
