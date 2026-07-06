"""标签管理测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_tags import (
    DuplicateTagError,
    SystemTagProtectedError,
    TagError,
    TagManager,
    TagNotFoundError,
    get_system_tags,
    is_system_tag,
)


def _q(db: Database, content: str = "题") -> int:
    return questions_crud.create(db, Question(content=content, answer=""))


def test_create_and_get_tag(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("我的标签", color="#ff0000")
    assert t.name == "我的标签"
    assert t.color == "#ff0000"
    assert mgr.get_tag(t.id).name == "我的标签"


def test_create_duplicate(db: Database) -> None:
    mgr = TagManager(db)
    mgr.create_tag("重复")
    with pytest.raises(DuplicateTagError):
        mgr.create_tag("重复")


def test_create_empty_name(db: Database) -> None:
    mgr = TagManager(db)
    with pytest.raises(TagError):
        mgr.create_tag("   ")


def test_get_missing_tag(db: Database) -> None:
    mgr = TagManager(db)
    with pytest.raises(TagNotFoundError):
        mgr.get_tag(999)


def test_update_tag(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("旧名")
    assert mgr.update_tag(t.id, name="新名", color="#00ff00")
    updated = mgr.get_tag(t.id)
    assert updated.name == "新名" and updated.color == "#00ff00"


def test_update_to_duplicate_name(db: Database) -> None:
    mgr = TagManager(db)
    mgr.create_tag("A")
    b = mgr.create_tag("B")
    with pytest.raises(DuplicateTagError):
        mgr.update_tag(b.id, name="A")


def test_seed_and_system_tags(db: Database) -> None:
    mgr = TagManager(db)
    ids = mgr.seed_system_tags()
    assert len(ids) == len(get_system_tags())
    # 幂等
    ids2 = mgr.seed_system_tags()
    assert ids == ids2
    assert len(mgr.get_all_tags()) == len(get_system_tags())


def test_system_tag_protected(db: Database) -> None:
    mgr = TagManager(db)
    mgr.seed_system_tags()
    classic = mgr.find_by_name("经典题")
    assert is_system_tag("经典题")
    with pytest.raises(SystemTagProtectedError):
        mgr.delete_tag(classic.id)
    with pytest.raises(SystemTagProtectedError):
        mgr.update_tag(classic.id, name="改名")


def test_delete_tag(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("临时")
    assert mgr.delete_tag(t.id) == 0
    with pytest.raises(TagNotFoundError):
        mgr.get_tag(t.id)


def test_delete_tag_with_associations(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("有关联")
    q = _q(db)
    mgr.add_tag_to_question(q, t.id)
    # 默认拒绝删除有关联的标签
    with pytest.raises(TagError):
        mgr.delete_tag(t.id)
    # 显式允许 -> 连带删除
    removed = mgr.delete_tag(t.id, delete_associations=True)
    assert removed == 1


def test_add_remove_tag_to_question(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("标签")
    q = _q(db)
    assert mgr.add_tag_to_question(q, t.id) is True
    assert mgr.add_tag_to_question(q, t.id) is False  # 幂等
    assert mgr.get_tag(t.id).question_count == 1
    tags = mgr.get_question_tags(q)
    assert len(tags) == 1 and tags[0].name == "标签"
    assert mgr.remove_tag_from_question(q, t.id) is True
    assert mgr.get_tag(t.id).question_count == 0


def test_batch_add_remove(db: Database) -> None:
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("T1"), mgr.create_tag("T2")
    q1, q2 = _q(db), _q(db)
    added = mgr.add_tags_to_questions([q1, q2], [t1.id, t2.id])
    assert added == 4
    removed = mgr.remove_tags_from_questions([q1], [t1.id])
    assert removed == 1


def test_tag_stats(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("统计")
    q = questions_crud.create(db, Question(content="题", answer="", difficulty=0.6))
    questions_crud.record_review(db, q, correct=True)
    questions_crud.record_review(db, q, correct=False)
    mgr.add_tag_to_question(q, t.id)
    stats = mgr.get_tag_stats(t.id)
    assert stats.question_count == 1
    assert stats.correct_rate == pytest.approx(0.5)
    assert stats.avg_difficulty == pytest.approx(0.6)


def test_get_tagged_question_ids(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("标签")
    q1, q2 = _q(db), _q(db)
    mgr.add_tag_to_question(q1, t.id)
    mgr.add_tag_to_question(q2, t.id)
    assert set(mgr.get_tagged_question_ids(t.id)) == {q1, q2}
