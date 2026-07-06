"""每日复习计划与复习量控制测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_review_scheduler import (
    InvalidLimitError,
    ReviewLimits,
    apply_limits,
    estimate_minutes,
    get_daily_plan,
)


def test_daily_plan_basic(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    plan = get_daily_plan(study_db, now=now)
    # 3 道已到期复习 + 3 道新题（2 道新题 + 1 道只作答未调度的错题，均无记忆状态）
    assert plan.due_count == 3
    assert plan.new_count == 3
    assert plan.total_count == 6
    assert plan.overdue_count == 3  # 都超期了
    assert plan.est_minutes > 0


def test_daily_plan_ordered(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    plan = get_daily_plan(study_db, now=now)
    ordered = plan.ordered_ids
    # 复习题在前，新题在后
    assert ordered[: plan.due_count] == plan.due_ids
    assert ordered[plan.due_count :] == plan.new_ids


def test_daily_plan_respects_new_quota(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    plan = get_daily_plan(study_db, limits=ReviewLimits(new_per_day=1), now=now)
    assert plan.new_count == 1  # 新题被限为 1


def test_daily_plan_respects_max_reviews(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    plan = get_daily_plan(study_db, limits=ReviewLimits(max_reviews_per_day=2, new_per_day=5), now=now)
    assert plan.due_count == 2  # 复习上限 2
    assert plan.dropped_due == 1  # 1 道被推迟
    assert plan.new_count == 0  # 配额已被复习占满


def test_apply_limits() -> None:
    sel = apply_limits([1, 2, 3], [4, 5], ReviewLimits(max_reviews_per_day=2, new_per_day=5))
    assert sel.due_ids == [1, 2]
    assert sel.dropped_due == 1
    assert sel.new_ids == []  # 配额被复习占满


def test_apply_limits_new_capped() -> None:
    sel = apply_limits([1], [2, 3, 4], ReviewLimits(max_reviews_per_day=10, new_per_day=2))
    assert sel.due_ids == [1]
    assert sel.new_ids == [2, 3]  # 新题上限 2


def test_estimate_minutes() -> None:
    assert estimate_minutes(4, ReviewLimits(seconds_per_question=90)) == 6.0


def test_invalid_limits() -> None:
    with pytest.raises(InvalidLimitError):
        ReviewLimits(new_per_day=-1)


def test_empty_db_plan(db: Database) -> None:
    plan = get_daily_plan(db)
    assert plan.total_count == 0
    assert plan.est_minutes == 0.0
