"""复习模式与提醒测试。"""

from __future__ import annotations

from datetime import timedelta

import pytest

from apex_db import Database
from apex_review_scheduler import (
    InvalidModeError,
    ReviewMode,
    build_queue,
    generate_reminders,
    milestone_reminder,
)
from apex_review_scheduler.reminders import ReminderType


def test_fsrs_mode(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    queue = build_queue(study_db, ReviewMode.FSRS, now=now)
    # 3 道到期复习题
    assert len(queue) == 3
    assert set(queue) == set(study_db._reviewed)  # type: ignore[attr-defined]


def test_free_mode(study_db: Database) -> None:
    queue = build_queue(study_db, ReviewMode.FREE)
    # 所有题（3 复习 + 2 新 + 1 错 = 6）
    assert len(queue) == 6


def test_wrong_mode(study_db: Database) -> None:
    queue = build_queue(study_db, ReviewMode.WRONG)
    assert set(queue) == set(study_db._wrong)  # type: ignore[attr-defined]


def test_random_mode_deterministic(study_db: Database) -> None:
    q1 = build_queue(study_db, ReviewMode.RANDOM, seed=42)
    q2 = build_queue(study_db, ReviewMode.RANDOM, seed=42)
    assert q1 == q2  # 同种子可重现
    assert set(q1) == set(build_queue(study_db, ReviewMode.FREE))  # 同一批题


def test_topic_mode_by_category(study_db: Database) -> None:
    queue = build_queue(study_db, ReviewMode.TOPIC, category="三角函数")
    assert set(queue) == set(study_db._new)  # type: ignore[attr-defined]


def test_topic_mode_by_knowledge(study_db: Database) -> None:
    queue = build_queue(study_db, ReviewMode.TOPIC, knowledge_id=study_db._kid)  # type: ignore[attr-defined]
    assert set(queue) == set(study_db._reviewed)  # type: ignore[attr-defined]


def test_topic_mode_requires_filter(study_db: Database) -> None:
    with pytest.raises(InvalidModeError):
        build_queue(study_db, ReviewMode.TOPIC)


def test_invalid_mode(study_db: Database) -> None:
    with pytest.raises(InvalidModeError):
        build_queue(study_db, "瞎写模式")


def test_queue_limit(study_db: Database) -> None:
    assert len(build_queue(study_db, ReviewMode.FREE, limit=2)) == 2


def test_string_mode(study_db: Database) -> None:
    # 接受字符串模式名
    assert build_queue(study_db, "wrong") == build_queue(study_db, ReviewMode.WRONG)


# ---- 提醒 ----


def test_reminder_streak_at_risk(study_db: Database) -> None:
    now = study_db._now.replace(hour=21)  # type: ignore[attr-defined]
    reminders = generate_reminders(study_db, studied_today=False, current_streak=10, now=now)
    types = {r.type for r in reminders}
    assert ReminderType.STREAK_AT_RISK in types
    # 按优先级降序，连胜将断最紧急
    assert reminders[0].type == ReminderType.STREAK_AT_RISK


def test_reminder_overdue(study_db: Database) -> None:
    now = study_db._now  # type: ignore[attr-defined]
    reminders = generate_reminders(study_db, studied_today=True, now=now)
    assert any(r.type == ReminderType.OVERDUE for r in reminders)


def test_no_reminder_when_studied_morning(study_db: Database) -> None:
    now = study_db._now.replace(hour=9)  # type: ignore[attr-defined]
    reminders = generate_reminders(study_db, studied_today=True, current_streak=5, now=now)
    # 早上 + 已学习 → 不应有连胜/每日提醒（可能仍有超期）
    types = {r.type for r in reminders}
    assert ReminderType.STREAK_AT_RISK not in types
    assert ReminderType.DAILY_STUDY not in types


def test_milestone_reminder() -> None:
    assert milestone_reminder(7) is not None
    assert milestone_reminder(100).type == ReminderType.MILESTONE
    assert milestone_reminder(5) is None
