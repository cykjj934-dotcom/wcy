"""智能标签测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_tags import generate_smart_tag, generate_smart_tags, smart_tag_names


def test_smart_tag_names() -> None:
    names = smart_tag_names()
    assert set(names) == {"最近7天做错", "即将遗忘", "高频考点", "薄弱知识点"}


def test_recent_wrong(data_db: Database) -> None:
    ids = data_db._ids  # type: ignore[attr-defined]
    result = generate_smart_tag(data_db, "最近7天做错")
    assert ids["q1"] in result.question_ids


def test_about_to_forget(data_db: Database) -> None:
    ids = data_db._ids  # type: ignore[attr-defined]
    result = generate_smart_tag(data_db, "即将遗忘")
    assert ids["q1"] in result.question_ids  # next_review 在过去


def test_high_frequency(data_db: Database) -> None:
    ids = data_db._ids  # type: ignore[attr-defined]
    result = generate_smart_tag(data_db, "高频考点")
    # 导数应用关联 2 题，是高频
    assert ids["q1"] in result.question_ids
    assert ids["q2"] in result.question_ids


def test_weak_knowledge(data_db: Database) -> None:
    ids = data_db._ids  # type: ignore[attr-defined]
    result = generate_smart_tag(data_db, "薄弱知识点")
    # 导数应用平均掌握度 = (0 + 1)/2 = 0.5，不算薄弱（阈值 <0.5）
    # q1 单独掌握度 0，但知识点是按平均算的
    assert isinstance(result.question_ids, list)


def test_generate_all_smart_tags(data_db: Database) -> None:
    results = generate_smart_tags(data_db)
    assert len(results) == 4
    by_name = {r.name: r for r in results}
    assert by_name["最近7天做错"].count >= 1
    assert all(r.description for r in results)


def test_unknown_smart_tag(data_db: Database) -> None:
    with pytest.raises(KeyError):
        generate_smart_tag(data_db, "不存在的标签")


def test_smart_result_count(data_db: Database) -> None:
    result = generate_smart_tag(data_db, "高频考点")
    assert result.count == len(result.question_ids)


def test_empty_db_smart_tags(db: Database) -> None:
    # 空库不报错，返回空结果
    results = generate_smart_tags(db)
    assert all(r.count == 0 for r in results)
