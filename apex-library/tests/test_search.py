"""题库筛选搜索测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.models import KnowledgeTag, Question
from apex_library import (
    InvalidSearchError,
    SearchFilter,
    SortBy,
    add_question,
    delete_question,
    search_questions,
)
from apex_tags import TagManager


def _seed(db: Database) -> dict:
    ids = {}
    ids["d1"] = add_question(db, Question(content="求导数A", answer="", category="导数",
                                          difficulty=0.3, quality_score=0.8))
    ids["d2"] = add_question(db, Question(content="求导数B压轴", answer="", category="导数",
                                          difficulty=0.9, quality_score=0.6, is_premium=True))
    ids["t1"] = add_question(db, Question(content="三角化简", answer="", category="三角函数",
                                          difficulty=0.5))
    return ids


def test_search_all(db: Database) -> None:
    _seed(db)
    result = search_questions(db)
    assert result.total == 3
    assert len(result.questions) == 3


def test_search_by_category(db: Database) -> None:
    _seed(db)
    result = search_questions(db, filter=SearchFilter(category="导数"))
    assert result.total == 2
    assert all(q.category == "导数" for q in result.questions)


def test_search_full_text(db: Database) -> None:
    _seed(db)
    result = search_questions(db, "三角")
    assert result.total == 1
    assert "三角" in result.questions[0].content


def test_search_difficulty_range(db: Database) -> None:
    _seed(db)
    result = search_questions(db, filter=SearchFilter(min_difficulty=0.8))
    assert result.total == 1  # 仅压轴题


def test_search_premium(db: Database) -> None:
    _seed(db)
    result = search_questions(db, filter=SearchFilter(is_premium=True))
    assert result.total == 1


def test_search_by_knowledge(db: Database) -> None:
    ids = _seed(db)
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    knowledge_crud.link_question(db, ids["d1"], k)
    result = search_questions(db, filter=SearchFilter(knowledge_id=k))
    assert result.total == 1
    assert result.questions[0].id == ids["d1"]


def test_search_by_tags_or(db: Database) -> None:
    ids = _seed(db)
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("标签1"), mgr.create_tag("标签2")
    mgr.add_tag_to_question(ids["d1"], t1.id)
    mgr.add_tag_to_question(ids["t1"], t2.id)
    result = search_questions(db, filter=SearchFilter(tag_ids=[t1.id, t2.id], tag_mode="OR"))
    assert result.total == 2


def test_search_by_tags_and(db: Database) -> None:
    ids = _seed(db)
    mgr = TagManager(db)
    t1, t2 = mgr.create_tag("A"), mgr.create_tag("B")
    mgr.add_tag_to_question(ids["d1"], t1.id)
    mgr.add_tag_to_question(ids["d1"], t2.id)
    mgr.add_tag_to_question(ids["d2"], t1.id)  # 只有 t1
    result = search_questions(db, filter=SearchFilter(tag_ids=[t1.id, t2.id], tag_mode="AND"))
    assert result.total == 1
    assert result.questions[0].id == ids["d1"]


def test_search_excludes_deleted(db: Database) -> None:
    ids = _seed(db)
    delete_question(db, ids["d1"], soft_delete=True)
    result = search_questions(db)
    assert result.total == 2
    assert ids["d1"] not in {q.id for q in result.questions}
    # include_deleted 时包含
    assert search_questions(db, include_deleted=True).total == 3


def test_search_sorting(db: Database) -> None:
    _seed(db)
    result = search_questions(db, sort_by=SortBy.DIFFICULTY, descending=True)
    diffs = [q.difficulty for q in result.questions]
    assert diffs == sorted(diffs, reverse=True)


def test_search_pagination(db: Database) -> None:
    for i in range(5):
        add_question(db, Question(content=f"题{i}", answer=""))
    page1 = search_questions(db, page=1, page_size=2)
    assert len(page1.questions) == 2
    assert page1.total == 5
    assert page1.total_pages == 3
    assert page1.has_next is True
    page3 = search_questions(db, page=3, page_size=2)
    assert len(page3.questions) == 1
    assert page3.has_next is False


def test_search_more_filters(db: Database) -> None:
    add_question(db, Question(content="导数应用题", answer="", category="导数",
                              sub_category="导数应用", source="高考真题",
                              quality_score=0.9, is_classic=True,
                              created_at="2026-06-21T10:00:00"))
    add_question(db, Question(content="另一题", answer="", category="导数",
                              source="模拟题", quality_score=0.3,
                              created_at="2026-01-01T10:00:00"))
    assert search_questions(db, filter=SearchFilter(sub_category="导数应用")).total == 1
    assert search_questions(db, filter=SearchFilter(source="高考真题")).total == 1
    assert search_questions(db, filter=SearchFilter(min_quality=0.8)).total == 1
    assert search_questions(db, filter=SearchFilter(is_classic=True)).total == 1
    assert search_questions(db, filter=SearchFilter(created_after="2026-06-01")).total == 1
    assert search_questions(db, filter=SearchFilter(created_before="2026-03-01")).total == 1
    assert search_questions(db, filter=SearchFilter(max_difficulty=0.6)).total == 2


def test_invalid_page(db: Database) -> None:
    with pytest.raises(InvalidSearchError):
        search_questions(db, page=0)


def test_invalid_tag_mode(db: Database) -> None:
    _seed(db)
    with pytest.raises(InvalidSearchError):
        search_questions(db, filter=SearchFilter(tag_ids=[1], tag_mode="XOR"))
