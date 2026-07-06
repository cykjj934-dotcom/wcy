"""错题归集与管理测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_mistakes import (
    MistakeBook,
    MistakeFilter,
    MistakeNotFoundError,
    MistakeStore,
    MistakeType,
    Severity,
    compute_severity,
    error_types,
    is_high_frequency,
    mistake_question_ids,
    wrong_count,
)


def test_mistake_question_ids(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    qids = set(mistake_question_ids(mistakes_db))
    # q1, q2, q3 都做错过
    assert qids == {ids["q1"], ids["q2"], ids["q3"]}


def test_wrong_count(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert wrong_count(mistakes_db, ids["q1"]) == 3
    assert wrong_count(mistakes_db, ids["q2"]) == 1


def test_high_frequency(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert is_high_frequency(mistakes_db, ids["q1"]) is True  # 错 3 次
    assert is_high_frequency(mistakes_db, ids["q3"]) is False  # 错 1 次


def test_error_types(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert MistakeType.CONCEPT in error_types(mistakes_db, ids["q1"])
    assert MistakeType.MISREAD in error_types(mistakes_db, ids["q3"])


def test_severity(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    assert compute_severity(mistakes_db, ids["q1"]) is Severity.IMPORTANT  # 错 3 次
    assert compute_severity(mistakes_db, ids["q3"]) is Severity.NORMAL  # 错 1 次


def test_build_entry(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    entry = book.build_entry(ids["q1"])
    assert entry.wrong_count == 3
    assert entry.is_high_frequency is True
    assert entry.consecutive_correct == 0  # 最近是错的
    assert MistakeType.CONCEPT in entry.error_types


def test_build_entry_no_mistake(db: Database) -> None:
    from apex_db.crud import questions as qc
    from apex_db.models import Question

    qid = qc.create(db, Question(content="题", answer=""))
    with pytest.raises(MistakeNotFoundError):
        MistakeBook(db).build_entry(qid)


def test_get_mistakes_sorted(mistakes_db: Database) -> None:
    book = MistakeBook(mistakes_db)
    entries = book.get_mistakes()
    assert len(entries) == 3
    # 按错误次数降序，q1（错3次）在前
    assert entries[0].wrong_count >= entries[-1].wrong_count


def test_get_mistakes_filter_high_freq(mistakes_db: Database) -> None:
    book = MistakeBook(mistakes_db)
    entries = book.get_mistakes(filter=MistakeFilter(high_frequency_only=True))
    assert all(e.is_high_frequency for e in entries)
    assert len(entries) == 1  # 只有 q1


def test_get_mistakes_filter_error_type(mistakes_db: Database) -> None:
    book = MistakeBook(mistakes_db)
    entries = book.get_mistakes(filter=MistakeFilter(error_type=MistakeType.CONCEPT))
    assert len(entries) == 1


def test_mark_error_type_override(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    book.mark_error_type(ids["q1"], MistakeType.TRAP)
    assert error_types(mistakes_db, ids["q1"]) == [MistakeType.TRAP]


def test_severity_override(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    book.set_severity(ids["q3"], Severity.SEVERE)
    assert compute_severity(mistakes_db, ids["q3"]) is Severity.SEVERE


def test_note(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    book.add_note(ids["q1"], "忘了求导公式")
    assert book.get_note(ids["q1"]) == "忘了求导公式"


def test_remove_and_restore(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    book.remove(ids["q3"])
    assert ids["q3"] not in mistake_question_ids(mistakes_db)
    assert book.restore(ids["q3"]) is True
    assert ids["q3"] in mistake_question_ids(mistakes_db)


def test_auto_remove_mastered(mistakes_db: Database) -> None:
    ids = mistakes_db._ids  # type: ignore[attr-defined]
    book = MistakeBook(mistakes_db)
    removed = book.auto_remove_mastered()
    # q2 连对 5 次 -> 完全掌握 -> 被移除
    assert ids["q2"] in removed
    assert ids["q2"] not in mistake_question_ids(mistakes_db)
