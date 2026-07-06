"""链接强度计算测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_links import (
    category_similarity,
    compute_strength,
    compute_strength_from_db,
    difficulty_closeness,
    jaccard,
    knowledge_overlap,
    method_similarity,
)


def test_jaccard() -> None:
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert jaccard({"a", "b"}, {"b", "c"}) == pytest.approx(1 / 3)
    assert jaccard(set(), set()) == 0.0
    assert jaccard({"a"}, set()) == 0.0


def test_category_similarity() -> None:
    assert category_similarity("导数", "导数", "求导", "求导") == 1.0
    assert category_similarity("导数", "导数", "求导", "积分") == 0.6
    assert category_similarity("导数", "三角函数") == 0.0


def test_difficulty_closeness() -> None:
    assert difficulty_closeness(0.5, 0.5) == 1.0
    assert difficulty_closeness(0.2, 0.7) == pytest.approx(0.5)
    assert difficulty_closeness(0.0, 1.0) == 0.0


def test_compute_strength_identical() -> None:
    b = compute_strength(
        knowledge_a={"导数"}, knowledge_b={"导数"},
        methods_a={"求导"}, methods_b={"求导"},
        category_a="导数", category_b="导数",
        sub_category_a="求导", sub_category_b="求导",
        difficulty_a=0.5, difficulty_b=0.5,
    )
    assert b.total == pytest.approx(1.0)
    assert b.knowledge == 1.0 and b.method == 1.0


def test_compute_strength_unrelated() -> None:
    b = compute_strength(
        knowledge_a={"导数"}, knowledge_b={"三角"},
        methods_a={"求导"}, methods_b={"辅助角"},
        category_a="导数", category_b="三角函数",
        difficulty_a=0.2, difficulty_b=0.9,
    )
    assert b.total < 0.2


def test_compute_strength_weights() -> None:
    # 仅知识点完全重合，其余为 0 -> 总分约等于 0.4 权重
    b = compute_strength(
        knowledge_a={"导数"}, knowledge_b={"导数"},
        methods_a=set(), methods_b=set(),
        category_a="", category_b="",
        difficulty_a=0.0, difficulty_b=1.0,
    )
    assert b.total == pytest.approx(0.4)


def test_compute_strength_from_db(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    # q1 与 q2：同考点(导数运算)、同解法、难度接近 -> 强
    strong = compute_strength_from_db(seeded_db, ids["q1"], ids["q2"])
    # q1 与 q4：不同分类、不同知识点 -> 弱
    weak = compute_strength_from_db(seeded_db, ids["q1"], ids["q4"])
    assert strong.total > weak.total
    assert strong.total > 0.4


def test_knowledge_and_method_helpers() -> None:
    assert knowledge_overlap({"a", "b"}, {"a"}) == pytest.approx(0.5)
    assert method_similarity({"求导"}, {"求导"}) == 1.0
