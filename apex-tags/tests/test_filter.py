"""标签筛选与搜索测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_tags import (
    InvalidFilterError,
    TagManager,
    filter_by_tags,
    search_tags,
    tag_cloud,
    tag_usage_stats,
)


def _q(db: Database, content: str = "题") -> int:
    return questions_crud.create(db, Question(content=content, answer=""))


def test_filter_and(db: Database) -> None:
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("A"), mgr.create_tag("B")
    q1, q2, q3 = _q(db), _q(db), _q(db)
    mgr.add_tags_to_questions([q1], [t1.id, t2.id])  # q1 同时有 A,B
    mgr.add_tag_to_question(q2, t1.id)  # q2 只有 A
    result = filter_by_tags(db, [t1.id, t2.id], mode="AND")
    ids = {q.id for q in result}
    assert ids == {q1}  # 只有 q1 同时含 A 和 B


def test_filter_or(db: Database) -> None:
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("A"), mgr.create_tag("B")
    q1, q2 = _q(db), _q(db)
    mgr.add_tag_to_question(q1, t1.id)
    mgr.add_tag_to_question(q2, t2.id)
    result = filter_by_tags(db, [t1.id, t2.id], mode="OR")
    assert {q.id for q in result} == {q1, q2}


def test_filter_empty_tags(db: Database) -> None:
    assert filter_by_tags(db, []) == []


def test_filter_invalid_mode(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("A")
    with pytest.raises(InvalidFilterError):
        filter_by_tags(db, [t.id], mode="XOR")


def test_filter_limit(db: Database) -> None:
    mgr = TagManager(db)
    t = mgr.create_tag("A")
    for _ in range(5):
        mgr.add_tag_to_question(_q(db), t.id)
    result = filter_by_tags(db, [t.id], mode="OR", limit=3)
    assert len(result) == 3


def test_search_tags(db: Database) -> None:
    mgr = TagManager(db)
    mgr.create_tag("导数专题")
    mgr.create_tag("导数压轴")
    mgr.create_tag("三角")
    results = search_tags(db, "导数")
    assert len(results) == 2


def test_tag_cloud(db: Database) -> None:
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("热门"), mgr.create_tag("冷门")
    for _ in range(3):
        mgr.add_tag_to_question(_q(db), t1.id)
    mgr.add_tag_to_question(_q(db), t2.id)
    cloud = tag_cloud(db)
    assert cloud[0].name == "热门"  # 按频率降序
    assert cloud[0].count == 3


def test_tag_cloud_top(db: Database) -> None:
    mgr = TagManager(db)
    for i in range(5):
        mgr.create_tag(f"标签{i}")
    assert len(tag_cloud(db, top=2)) == 2


def test_tag_usage_stats(db: Database) -> None:
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("用过"), mgr.create_tag("没用")
    mgr.add_tag_to_question(_q(db), t1.id)
    stats = tag_usage_stats(db)
    assert stats["total_tags"] == 2
    assert stats["used_tags"] == 1
    assert stats["unused_tags"] == 1
    assert stats["total_associations"] == 1
