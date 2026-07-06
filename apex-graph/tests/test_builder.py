"""图谱构建测试。"""

from __future__ import annotations

from apex_db import Database
from apex_graph import (
    GraphFilter,
    NodeKind,
    build_combined_graph,
    build_knowledge_graph,
    build_question_graph,
    category_color,
    knowledge_mastery,
    mastery_color,
    question_mastery,
)


def test_build_question_graph(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    assert g.node_count == 4  # 4 道题
    assert g.edge_count == 3  # 3 条链接
    assert all(n.kind is NodeKind.QUESTION for n in g.nodes)


def test_question_node_attributes(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    q1 = g.get_node(f"q{ids['q1']}")
    assert q1.color == category_color("导数")
    assert q1.mastery == 1.0  # 2/2 正确
    assert q1.size > 10  # 质量分加成


def test_question_graph_filter_by_category(graph_db: Database) -> None:
    g = build_question_graph(graph_db, GraphFilter(category="三角函数"))
    assert g.node_count == 1
    assert g.edge_count == 0  # 三角题孤立


def test_question_graph_filter_by_difficulty(graph_db: Database) -> None:
    g = build_question_graph(graph_db, GraphFilter(min_difficulty=0.8))
    assert g.node_count == 1  # 仅压轴题 q3


def test_build_knowledge_graph(graph_db: Database) -> None:
    g = build_knowledge_graph(graph_db)
    assert g.node_count == 3  # 3 个知识点
    assert all(n.kind is NodeKind.KNOWLEDGE for n in g.nodes)
    # 层级边：导数运算 -> 单调性
    assert any(e.edge_type == "hierarchy" for e in g.edges)


def test_knowledge_graph_filter(graph_db: Database) -> None:
    g = build_knowledge_graph(graph_db, category="三角函数")
    assert g.node_count == 1


def test_build_combined_graph(graph_db: Database) -> None:
    g = build_combined_graph(graph_db)
    assert g.node_count == 7  # 4 题 + 3 知识点
    kinds = {n.kind for n in g.nodes}
    assert NodeKind.QUESTION in kinds and NodeKind.KNOWLEDGE in kinds
    # 有 question->knowledge 的 covers 边
    assert any(e.edge_type == "covers" for e in g.edges)


def test_question_mastery(graph_db: Database) -> None:
    ids = graph_db._ids  # type: ignore[attr-defined]
    assert question_mastery(graph_db, ids["q1"]) == 1.0
    assert question_mastery(graph_db, ids["q3"]) == 0.0  # 0/1 正确
    assert question_mastery(graph_db, ids["q4"]) == 0.0  # 无作答


def test_knowledge_mastery(graph_db: Database) -> None:
    ids = graph_db._ids  # type: ignore[attr-defined]
    m = knowledge_mastery(graph_db, ids["k_d"])
    assert 0.0 <= m <= 1.0


def test_mastery_color() -> None:
    assert mastery_color(0.9) == "#2A9D8F"  # 绿
    assert mastery_color(0.5) == "#E9C46A"  # 黄
    assert mastery_color(0.1) == "#E76F51"  # 红


def test_category_color_default() -> None:
    assert category_color("未知分类") == "#888888"
