"""apex-review-engine 周/月/季度复盘 + 统计 + 避坑手册 + 周期工具测试。"""

from __future__ import annotations

import time
from datetime import date

import pytest

from apex_db import Database

from apex_review_engine import (
    InvalidPeriodError,
    Period,
    PeriodType,
    compute_overview,
    error_frequency,
    generate_handbook,
    generate_monthly_review,
    generate_quarterly_review,
    generate_weekly_review,
    get_weekly_history,
    latest_weekly,
    render_handbook_markdown,
)
from apex_review_engine.statistics import period_attempts

from .conftest import REF_DATE


# ---------------------------------------------------------------------------
# 周期工具
# ---------------------------------------------------------------------------
class TestPeriod:
    def test_for_week_monday_start(self) -> None:
        p = Period.for_week(date(2026, 6, 24))  # 周三
        assert p.start == date(2026, 6, 22)  # 周一
        assert p.end == date(2026, 6, 28)  # 周日
        assert p.days == 7

    def test_for_month(self) -> None:
        p = Period.for_month(2026, 2)
        assert p.start == date(2026, 2, 1)
        assert p.end == date(2026, 2, 28)
        assert p.period_type is PeriodType.MONTHLY

    def test_for_quarter(self) -> None:
        p = Period.for_quarter(2026, 2)
        assert p.start == date(2026, 4, 1)
        assert p.end == date(2026, 6, 30)

    def test_invalid_month(self) -> None:
        with pytest.raises(InvalidPeriodError):
            Period.for_month(2026, 13)

    def test_invalid_quarter(self) -> None:
        with pytest.raises(InvalidPeriodError):
            Period.for_quarter(2026, 5)

    def test_end_exclusive(self) -> None:
        p = Period.for_week(REF_DATE)
        assert p.end_exclusive_iso == "2026-06-29"


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
class TestStatistics:
    def test_period_attempts(self, review_db: Database) -> None:
        attempts = period_attempts(review_db, Period.for_week(REF_DATE))
        assert len(attempts) == 4

    def test_period_excludes_outside(self, review_db: Database) -> None:
        # 上个月的周期内没有 attempt。
        assert period_attempts(review_db, Period.for_month(2026, 1)) == []

    def test_overview(self, review_db: Database) -> None:
        o = compute_overview(review_db, Period.for_week(REF_DATE))
        assert o.total == 4 and o.correct == 1 and o.wrong == 3
        assert o.accuracy == 0.25
        assert o.new_knowledge == 1

    def test_error_frequency(self, review_db: Database) -> None:
        errors = error_frequency(review_db, Period.for_week(REF_DATE))
        assert errors[0].error_type == "概念错误"  # 出现 2 次，最多
        assert errors[0].count == 2
        assert "函数" in errors[0].scenarios
        assert errors[0].recommended_question_ids


# ---------------------------------------------------------------------------
# 避坑手册
# ---------------------------------------------------------------------------
class TestHandbook:
    def test_generate(self, review_db: Database) -> None:
        hb = generate_handbook(review_db, Period.for_week(REF_DATE))
        assert hb.overview.total == 4
        assert hb.top_errors and hb.top_errors[0].avoidance  # 有避坑口诀
        assert hb.methodology
        assert hb.next_focus

    def test_avoidance_templates(self, review_db: Database) -> None:
        hb = generate_handbook(review_db, Period.for_week(REF_DATE))
        concept = next(e for e in hb.top_errors if e.error_type == "概念错误")
        assert "概念" in concept.avoidance

    def test_render_markdown(self, review_db: Database) -> None:
        hb = generate_handbook(review_db, Period.for_week(REF_DATE))
        md = render_handbook_markdown(hb)
        assert "个人避坑手册" in md and "高频错误" in md and "避坑口诀" in md

    def test_ai_enrichment(self, review_db: Database, make_client) -> None:
        # generate_handbook 先调方法论提炼（需 list），再调避坑增强（需 dict）。
        methodology_payload = ["AI方法论一", "AI方法论二"]
        enrich_payload = {
            "errors": [{"error_type": "概念错误", "root_cause": "AI根因", "avoidance": "AI口诀"}],
            "next_focus": ["AI下期重点"],
        }
        client = make_client([methodology_payload, enrich_payload])
        hb = generate_handbook(review_db, Period.for_week(REF_DATE), client=client)
        assert hb.source == "ai"
        concept = next(e for e in hb.top_errors if e.error_type == "概念错误")
        assert concept.avoidance == "AI口诀"
        assert hb.next_focus == ["AI下期重点"]


# ---------------------------------------------------------------------------
# 周复盘
# ---------------------------------------------------------------------------
class TestWeeklyReview:
    def test_generate_and_persist(self, review_db: Database) -> None:
        review = generate_weekly_review(review_db, reference_date=REF_DATE)
        assert review.overview.total == 4
        assert review.review_id is not None
        assert review.weak_points  # 对数函数薄弱
        assert review.content_markdown

    def test_history(self, review_db: Database) -> None:
        generate_weekly_review(review_db, reference_date=REF_DATE)
        history = get_weekly_history(review_db)
        assert len(history) == 1
        assert history[0].review_type == "weekly"
        assert latest_weekly(review_db) is not None

    def test_no_persist(self, review_db: Database) -> None:
        review = generate_weekly_review(review_db, reference_date=REF_DATE, persist=False)
        assert review.review_id is None
        assert get_weekly_history(review_db) == []

    def test_mastery_change_second_run(self, review_db: Database) -> None:
        # 第一次建立快照，第二次应能算出变化（这里掌握度不变 → flat）。
        generate_weekly_review(review_db, reference_date=REF_DATE)
        review2 = generate_weekly_review(review_db, reference_date=REF_DATE)
        assert isinstance(review2.mastery_changes, list)

    def test_submit_job(self, review_db: Database, job_manager) -> None:
        job_id = generate_weekly_review and __import__("apex_review_engine").submit_weekly_job(
            review_db, reference_date=REF_DATE
        )
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job.status.value == "completed"
        assert job.result_data["total"] == 4


# ---------------------------------------------------------------------------
# 月 / 季度复盘
# ---------------------------------------------------------------------------
class TestMonthlyQuarterly:
    def test_monthly(self, review_db: Database) -> None:
        review = generate_monthly_review(review_db, 2026, 6)
        assert review.period.label == "2026 年 6 月"
        assert review.trend  # 周趋势点
        assert review.review_id is not None

    def test_monthly_invalid(self, review_db: Database) -> None:
        with pytest.raises(InvalidPeriodError):
            generate_monthly_review(review_db, 2026, 13)

    def test_quarterly(self, review_db: Database) -> None:
        review = generate_quarterly_review(review_db, 2026, 2)
        assert review.period.label == "2026 年 Q2"
        assert "完整性" in review.content_markdown
        assert len(review.trend) == 3  # 三个月

    def test_quarterly_invalid(self, review_db: Database) -> None:
        with pytest.raises(InvalidPeriodError):
            generate_quarterly_review(review_db, 2026, 0)

    def test_monthly_history(self, review_db: Database) -> None:
        from apex_review_engine import get_monthly_history, latest_monthly

        generate_monthly_review(review_db, 2026, 6)
        assert len(get_monthly_history(review_db)) == 1
        assert latest_monthly(review_db) is not None

    def test_quarterly_history(self, review_db: Database) -> None:
        from apex_review_engine import get_quarterly_history

        generate_quarterly_review(review_db, 2026, 2)
        assert len(get_quarterly_history(review_db)) == 1

    def test_monthly_job(self, review_db: Database, job_manager) -> None:
        from apex_review_engine import submit_monthly_job

        job_id = submit_monthly_job(review_db, 2026, 6)
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        assert job_manager.get_job(job_id).status.value == "completed"

    def test_quarterly_job(self, review_db: Database, job_manager) -> None:
        from apex_review_engine import submit_quarterly_job

        job_id = submit_quarterly_job(review_db, 2026, 2)
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        assert job_manager.get_job(job_id).status.value == "completed"
