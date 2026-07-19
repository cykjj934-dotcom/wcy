"""复习调度测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

from apex_db import Database
from apex_db.crud import memory as memory_crud
from apex_fsrs import Rating, ReviewScheduler


def test_schedule_persists_state(qdb: Database) -> None:
    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sched = ReviewScheduler(qdb)
    result = sched.schedule_review(qid, Rating.GOOD)
    assert result.interval_days >= 1
    # 状态已写入 memory_states
    state = memory_crud.get_for_question(qdb, qid)
    assert state is not None
    assert state.stability > 0
    assert state.repetitions == 1
    assert state.next_review is not None


def test_schedule_multiple_reviews(qdb: Database) -> None:
    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sched = ReviewScheduler(qdb)
    now = datetime(2026, 1, 1, 12, 0, 0)
    r1 = sched.schedule_review(qid, Rating.GOOD, now=now)
    now2 = now + timedelta(days=r1.interval_days)
    r2 = sched.schedule_review(qid, Rating.GOOD, now=now2)
    state = memory_crud.get_for_question(qdb, qid)
    assert state.repetitions == 2
    assert r2.card.stability > r1.card.stability  # 稳定性增长


def test_get_due_items(qdb: Database) -> None:
    sched = ReviewScheduler(qdb)
    now = datetime(2026, 1, 1, 12, 0, 0)
    for qid in qdb._ids:  # type: ignore[attr-defined]
        sched.schedule_review(qid, Rating.GOOD, now=now)
    # 远未来时全部到期
    future = now + timedelta(days=3650)
    due = sched.get_due_items(now=future)
    assert len(due) == 3
    # 按超期天数降序
    assert due[0].overdue_days >= due[-1].overdue_days


def test_is_due_reflects_next_review(qdb: Database) -> None:
    """is_due 标记必须与 next_review 一致（之前硬编码为 False）。"""
    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sched = ReviewScheduler(qdb)
    sched.schedule_review(qid, Rating.GOOD)
    state = memory_crud.get_for_question(qdb, qid)
    assert state is not None
    assert state.is_due == (datetime.fromisoformat(state.next_review) <= datetime.now())


def test_count_due(qdb: Database) -> None:
    sched = ReviewScheduler(qdb)
    now = datetime(2026, 1, 1, 12, 0, 0)
    sched.schedule_review(qdb._ids[0], Rating.GOOD, now=now)  # type: ignore[attr-defined]
    # 刚复习完，短期内不到期
    assert sched.count_due(now=now) == 0
    assert sched.count_due(now=now + timedelta(days=3650)) >= 1


def test_get_retrievability(qdb: Database) -> None:
    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sched = ReviewScheduler(qdb)
    now = datetime(2026, 1, 1, 12, 0, 0)
    sched.schedule_review(qid, Rating.GOOD, now=now)
    # 刚复习时 R 接近 1
    r_now = sched.get_retrievability(qid, now=now)
    assert r_now > 0.9
    # 一段时间后 R 下降
    r_later = sched.get_retrievability(qid, now=now + timedelta(days=30))
    assert r_later < r_now


def test_retrievability_no_state(qdb: Database) -> None:
    sched = ReviewScheduler(qdb)
    assert sched.get_retrievability(qdb._ids[0]) == 0.0  # type: ignore[attr-defined]


def test_again_increases_lapses(qdb: Database) -> None:
    qid = qdb._ids[0]  # type: ignore[attr-defined]
    sched = ReviewScheduler(qdb)
    now = datetime(2026, 1, 1)
    sched.schedule_review(qid, Rating.GOOD, now=now)
    sched.schedule_review(qid, Rating.AGAIN, now=now + timedelta(days=5))
    state = memory_crud.get_for_question(qdb, qid)
    assert state.lapses == 1
