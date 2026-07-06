"""双向链接表测试。"""

from __future__ import annotations

import pytest

from apex_db import Database, DatabaseError
from apex_db.crud import links, questions
from apex_db.models import Question


def _make_questions(db: Database, n: int) -> list[int]:
    return [questions.create(db, Question(content=f"Q{i}", answer="")) for i in range(n)]


def test_create_and_get_link(db: Database) -> None:
    a, b = _make_questions(db, 2)
    lid = links.create(db, a, b, "变式", strength=0.8, description="同一母题变式")
    link = links.get(db, lid)
    assert link is not None
    assert link.from_question_id == a and link.to_question_id == b
    assert link.link_type == "变式" and link.strength == 0.8
    assert link.created_at is not None


def test_self_link_rejected(db: Database) -> None:
    (a,) = _make_questions(db, 1)
    with pytest.raises(DatabaseError):
        links.create(db, a, a, "同考点")


def test_neighbors_bidirectional(db: Database) -> None:
    a, b, c = _make_questions(db, 3)
    links.create(db, a, b, "变式")
    links.create(db, c, a, "进阶")  # c -> a，对 a 是 incoming
    nbrs = links.neighbors(db, a)
    qids = {n.question_id for n in nbrs}
    assert qids == {b, c}
    directions = {n.question_id: n.direction for n in nbrs}
    assert directions[b] == "outgoing"
    assert directions[c] == "incoming"


def test_neighbors_filter_by_type(db: Database) -> None:
    a, b, c = _make_questions(db, 3)
    links.create(db, a, b, "变式")
    links.create(db, a, c, "同考点")
    only_variant = links.neighbors(db, a, link_type="变式")
    assert len(only_variant) == 1 and only_variant[0].question_id == b


def test_degree(db: Database) -> None:
    a, b, c = _make_questions(db, 3)
    links.create(db, a, b, "变式")
    links.create(db, c, a, "进阶")
    assert links.degree(db, a) == 2
    assert links.degree(db, b) == 1


def test_exists_and_unique(db: Database) -> None:
    a, b = _make_questions(db, 2)
    links.create(db, a, b, "变式")
    assert links.exists(db, a, b, "变式") is True
    assert links.exists(db, a, b, "同考点") is False


def test_list_by_type_and_delete(db: Database) -> None:
    a, b, c = _make_questions(db, 3)
    l1 = links.create(db, a, b, "变式", strength=0.9)
    links.create(db, a, c, "变式", strength=0.3)
    variants = links.list_by_type(db, "变式")
    assert len(variants) == 2
    assert variants[0].strength >= variants[1].strength  # 按强度降序
    assert links.delete(db, l1)
    assert len(links.list_by_type(db, "变式")) == 1


def test_link_cascade_on_question_delete(db: Database) -> None:
    a, b = _make_questions(db, 2)
    links.create(db, a, b, "变式")
    questions.delete(db, a)
    assert links.list_by_type(db, "变式") == []
