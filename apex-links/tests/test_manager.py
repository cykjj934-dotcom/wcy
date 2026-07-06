"""链接管理与反向链接测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_links import (
    DuplicateLinkError,
    LinkManager,
    LinkNotFoundError,
    LinkType,
    SelfLinkError,
    all_link_types,
)
from apex_links.exceptions import InvalidLinkTypeError


def _q(db: Database, content: str = "题", **kw) -> int:
    return questions_crud.create(db, Question(content=content, answer="", **kw))


def test_add_and_get_outgoing(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    link = mgr.add_link(a, b, "变式", strength=0.8, description="参数变化")
    assert link.link_type == "变式"
    out = mgr.get_links(a, "outgoing")
    assert len(out) == 1
    assert out[0].other_id == b and out[0].direction == "outgoing"


def test_reverse_link_auto_visible(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    mgr.add_link(a, b, "同考点", strength=0.7)
    # 题 B 应能看到来自 A 的反向链接，无需重复建链
    incoming = mgr.get_links(b, "incoming")
    assert len(incoming) == 1
    assert incoming[0].other_id == a
    assert incoming[0].direction == "incoming"


def test_directional_type_inverted_on_reverse(db: Database) -> None:
    a, b = _q(db, "基础题"), _q(db, "进阶题")
    mgr = LinkManager(db)
    # A →进阶→ B：从 B 看，A 是它的"基础"
    mgr.add_link(a, b, "进阶", strength=0.6)
    assert mgr.get_links(a, "outgoing")[0].link_type == "进阶"
    assert mgr.get_links(b, "incoming")[0].link_type == "基础"


def test_both_direction(db: Database) -> None:
    a, b, c = _q(db, "A"), _q(db, "B"), _q(db, "C")
    mgr = LinkManager(db)
    mgr.add_link(a, b, "变式")
    mgr.add_link(c, a, "进阶")  # c -> a
    both = mgr.get_links(a, "both")
    assert len(both) == 2
    assert {v.other_id for v in both} == {b, c}


def test_remove_link_removes_reverse(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    link = mgr.add_link(a, b, "变式")
    assert mgr.remove_link(link.id)
    assert mgr.get_links(a, "outgoing") == []
    assert mgr.get_links(b, "incoming") == []


def test_self_link_rejected(db: Database) -> None:
    a = _q(db, "A")
    mgr = LinkManager(db)
    with pytest.raises(SelfLinkError):
        mgr.add_link(a, a, "变式")


def test_duplicate_link_rejected(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    mgr.add_link(a, b, "变式")
    with pytest.raises(DuplicateLinkError):
        mgr.add_link(a, b, "变式")
    # 不同类型不算重复
    mgr.add_link(a, b, "同考点")


def test_invalid_link_type(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    with pytest.raises(InvalidLinkTypeError):
        mgr.add_link(a, b, "瞎写的类型")


def test_update_strength(db: Database) -> None:
    a, b = _q(db, "A"), _q(db, "B")
    mgr = LinkManager(db)
    link = mgr.add_link(a, b, "变式", strength=0.5)
    assert mgr.update_link_strength(link.id, 0.95)
    assert mgr.get_link(link.id).strength == 0.95
    # 越界被钳制
    mgr.update_link_strength(link.id, 5.0)
    assert mgr.get_link(link.id).strength == 1.0


def test_update_missing_link(db: Database) -> None:
    mgr = LinkManager(db)
    with pytest.raises(LinkNotFoundError):
        mgr.update_link_strength(9999, 0.5)


def test_get_link_types() -> None:
    types = all_link_types()
    assert set(types) >= {"变式", "同考点", "解法相似", "进阶", "基础", "对比", "母题-子题"}
    assert len(LinkType) == 7


def test_links_sorted_by_strength(db: Database) -> None:
    a, b, c = _q(db, "A"), _q(db, "B"), _q(db, "C")
    mgr = LinkManager(db)
    mgr.add_link(a, b, "变式", strength=0.3)
    mgr.add_link(a, c, "同考点", strength=0.9)
    out = mgr.get_links(a, "outgoing")
    assert out[0].strength >= out[1].strength


def test_neighbors_and_degree(db: Database) -> None:
    a, b, c = _q(db, "A"), _q(db, "B"), _q(db, "C")
    mgr = LinkManager(db)
    mgr.add_link(a, b, "变式")
    mgr.add_link(c, a, "进阶")
    assert mgr.neighbors(a) == sorted([b, c])
    assert mgr.degree(a) == 2


def test_invalid_direction(db: Database) -> None:
    a = _q(db, "A")
    mgr = LinkManager(db)
    with pytest.raises(ValueError):
        mgr.get_links(a, "sideways")
