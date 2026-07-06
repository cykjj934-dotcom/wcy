"""记忆统计分析与参数优化测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from apex_db import Database
from apex_fsrs import (
    OptimizationError,
    Rating,
    ReviewScheduler,
    build_sequences_from_db,
    category_mastery,
    compute_loss,
    due_forecast,
    forgetting_curve,
    knowledge_mastery,
    memory_health,
    optimize,
    weak_knowledge_top,
)
from apex_fsrs.defaults import DEFAULT_PARAMETERS


def _review_all(qdb: Database, rating: Rating, now: datetime) -> None:
    sched = ReviewScheduler(qdb)
    for qid in qdb._ids:  # type: ignore[attr-defined]
        sched.schedule_review(qid, rating, now=now)


def test_knowledge_mastery(qdb: Database) -> None:
    now = datetime(2026, 1, 1)
    _review_all(qdb, Rating.GOOD, now)
    entries = knowledge_mastery(qdb, now=now)
    assert entries
    assert all(0 <= e.mastery <= 100 for e in entries)
    # 刚复习完掌握度应较高
    assert entries[0].mastery > 50


def test_weak_knowledge_top(qdb: Database) -> None:
    now = datetime(2026, 1, 1)
    _review_all(qdb, Rating.GOOD, now)
    # 很久以后查看，掌握度衰减
    weak = weak_knowledge_top(qdb, n=5, now=now + timedelta(days=3650))
    assert len(weak) <= 5
    assert weak[0].mastery < 50


def test_category_mastery(qdb: Database) -> None:
    now = datetime(2026, 1, 1)
    _review_all(qdb, Rating.GOOD, now)
    entries = category_mastery(qdb, now=now)
    assert any(e.name == "导数" for e in entries)


def test_memory_health(qdb: Database) -> None:
    now = datetime(2026, 1, 1)
    _review_all(qdb, Rating.GOOD, now)
    health = memory_health(qdb, now=now)
    assert health["tracked"] == 3
    assert 0 <= health["health"] <= 100
    assert health["avg_retrievability"] > 0.8  # 刚复习


def test_memory_health_empty(db: Database) -> None:
    health = memory_health(db)
    assert health["health"] == 0.0
    assert health["tracked"] == 0


def test_forgetting_curve() -> None:
    curve = forgetting_curve(20.0, max_days=30, points=7)
    assert len(curve) == 7
    assert curve[0] == (0.0, 1.0)  # t=0, R=1
    # R 单调递减
    rs = [r for _, r in curve]
    assert rs == sorted(rs, reverse=True)


def test_due_forecast(qdb: Database) -> None:
    now = datetime(2026, 1, 1)
    _review_all(qdb, Rating.GOOD, now)
    forecast = due_forecast(qdb, days=7, now=now)
    assert len(forecast) == 7
    assert all(isinstance(c, int) for _, c in forecast)


def test_compute_loss_runs() -> None:
    sequences = [
        [(Rating.GOOD, 0.0), (Rating.GOOD, 3.0), (Rating.GOOD, 7.0)],
        [(Rating.GOOD, 0.0), (Rating.AGAIN, 10.0), (Rating.GOOD, 1.0)],
    ]
    loss = compute_loss(DEFAULT_PARAMETERS, sequences)
    assert loss >= 0.0


def test_optimize_improves_or_equal() -> None:
    # 构造一批"答对"序列，优化后损失不应变差
    sequences = [
        [(Rating.GOOD, 0.0), (Rating.GOOD, 2.0), (Rating.GOOD, 5.0), (Rating.GOOD, 10.0)]
        for _ in range(5)
    ]
    result = optimize(sequences, rounds=1)
    assert len(result.parameters) == 19
    assert result.loss_after <= result.loss_before + 1e-9


def test_optimize_insufficient_samples() -> None:
    with pytest.raises(OptimizationError):
        optimize([[(Rating.GOOD, 0.0)]], min_samples=8)


def test_method_mastery(qdb: Database) -> None:
    from apex_db.crud import attempts as attempts_crud
    from apex_db.crud import solutions as solutions_crud
    from apex_db.models import Attempt, Solution
    from apex_fsrs import method_mastery

    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sid = solutions_crud.create(qdb, Solution(question_id=qid, method_name="求导法则",
                                              method_category="导数", content="."))
    # 用该方法答题：2 对 1 错 -> 掌握度 ~66.67%
    attempts_crud.create(qdb, Attempt(question_id=qid, is_correct=True, used_solution_id=sid))
    attempts_crud.create(qdb, Attempt(question_id=qid, is_correct=True, used_solution_id=sid))
    attempts_crud.create(qdb, Attempt(question_id=qid, is_correct=False, used_solution_id=sid))
    entries = method_mastery(qdb)
    assert entries
    deriv = next(e for e in entries if e.name == "导数")
    assert deriv.mastery == pytest.approx(66.67, abs=0.1)
    assert deriv.item_count == 3


def test_method_mastery_empty(db: Database) -> None:
    from apex_fsrs import method_mastery

    assert method_mastery(db) == []


def test_question_current_r_no_state(qdb: Database) -> None:
    from apex_fsrs import question_current_r

    # 未复习过的题 R = 0
    assert question_current_r(qdb, qdb._ids[0]) == 0.0  # type: ignore[attr-defined]


def test_build_sequences_from_db(qdb: Database) -> None:
    from apex_db.crud import attempts as attempts_crud
    from apex_db.models import Attempt

    qid = qdb._ids[0]  # type: ignore[attr-defined]
    base = datetime(2026, 1, 1)
    for i in range(3):
        attempts_crud.create(qdb, Attempt(
            question_id=qid, is_correct=True, rating="good",
            created_at=(base + timedelta(days=i * 2)).isoformat(timespec="seconds"),
        ))
    sequences = build_sequences_from_db(qdb)
    assert sequences
    assert len(sequences[0]) == 3
    # 第二次起 elapsed > 0
    assert sequences[0][1][1] > 0
