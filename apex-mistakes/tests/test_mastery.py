"""掌握追踪与练习测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_mistakes import (
    InvalidPracticeModeError,
    MasteryLevel,
    PracticeMode,
    consecutive_correct,
    get_mistake_practice,
    is_mastered,
    mastery_level,
    mistake_question_ids,
    question_mastery,
    record_practice_result,
    wrong_count,
)


def test_mastery_level_mapping() -> None:
    assert mastery_level(0) is MasteryLevel.NOT_MASTERED
    assert mastery_level(2) is MasteryLevel.INITIAL
    assert mastery_level(3) is MasteryLevel.BASIC
    assert mastery_level(5) is MasteryLevel.FULL


def test_mastery_color() -> None:
    assert MasteryLevel.NOT_MASTERED.color == "red"
    assert MasteryLevel.FULL.color == "green"


def test_consecutive_correct(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert consecutive_correct(mistakes_db, ids["q1"]) == 0  # 最近错
    assert consecutive_correct(mistakes_db, ids["q2"]) == 5  # 连对 5 次


def test_question_mastery(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert question_mastery(mistakes_db, ids["q1"]) is MasteryLevel.NOT_MASTERED
    assert question_mastery(mistakes_db, ids["q2"]) is MasteryLevel.FULL


def test_is_mastered(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert is_mastered(mistakes_db, ids["q2"]) is True
    assert is_mastered(mistakes_db, ids["q1"]) is False


def test_practice_random_deterministic(mistakes_db: Database) -> None:
    q1 = get_mistake_practice(mistakes_db, mode="random", seed=1)
    q2 = get_mistake_practice(mistakes_db, mode="random", seed=1)
    assert q1 == q2


def test_practice_high_frequency(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    queue = get_mistake_practice(mistakes_db, mode=PracticeMode.HIGH_FREQUENCY)
    # q1 错最多，排第一
    assert queue[0] == ids["q1"]


def test_practice_recent(mistakes_db: Database) -> None:
    queue = get_mistake_practice(mistakes_db, mode="recent")
    assert len(queue) >= 1


def test_practice_weak_topic(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    queue = get_mistake_practice(mistakes_db, mode="weak_topic", knowledge_id=ids["k"])
    # 关联该知识点的题（q1,q2）应排在前
    assert queue[0] in (ids["q1"], ids["q2"])


def test_practice_count_limit(mistakes_db: Database) -> None:
    assert len(get_mistake_practice(mistakes_db, count=1)) == 1


def test_practice_invalid_mode(mistakes_db: Database) -> None:
    with pytest.raises(InvalidPracticeModeError):
        get_mistake_practice(mistakes_db, mode="瞎写")


def test_record_practice_result(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    before = wrong_count(mistakes_db, ids["q1"])
    # 答对一次，错误次数不变，连续正确变 1
    mastered = record_practice_result(mistakes_db, ids["q1"], is_correct=True)
    assert mastered is False
    assert consecutive_correct(mistakes_db, ids["q1"]) == 1
    assert wrong_count(mistakes_db, ids["q1"]) == before


def test_record_practice_auto_remove(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    q = ids["q3"]
    # 连对 5 次使其完全掌握
    for i in range(4):
        record_practice_result(mistakes_db, q, is_correct=True)
    mastered = record_practice_result(mistakes_db, q, is_correct=True, auto_remove_mastered=True)
    assert mastered is True
    assert q not in mistake_question_ids(mistakes_db)
