"""图谱构建测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.models import KnowledgeTag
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


def test_build_combined_graph_filters_knowledge_too(graph_db: Database) -> None:
    """分类筛选同时作用于题目与知识点：三角分类只留 q4 + 三角知识点。"""
    g = build_combined_graph(graph_db, GraphFilter(category="三角函数"))
    assert g.node_count == 2  # q4 + k_t
    kinds = {n.kind for n in g.nodes}
    assert kinds == {NodeKind.QUESTION, NodeKind.KNOWLEDGE}
    assert all(
        (n.kind is NodeKind.KNOWLEDGE and n.category == "三角函数") or n.kind is NodeKind.QUESTION
        for n in g.nodes
    )


def test_question_mastery(graph_db: Database) -> None:
    ids = graph_db._ids  # type: ignore[attr-defined]
    assert question_mastery(graph_db, ids["q1"]) == 1.0
    assert question_mastery(graph_db, ids["q3"]) == 0.0  # 0/1 正确
    assert question_mastery(graph_db, ids["q4"]) == 0.0  # 无作答


def test_knowledge_mastery(graph_db: Database) -> None:
    ids = graph_db._ids  # type: ignore[attr-defined]
    m = knowledge_mastery(graph_db, ids["k_d"])
    assert 0.0 <= m <= 1.0


def _set_retrievability(db: Database, question_id: int, retrievability: float) -> None:
    db.execute(
        "INSERT INTO memory_states "
        "(question_id, stability, difficulty, retrievability, repetitions, lapses, is_due) "
        "VALUES (?, 1.0, 0.5, ?, 1, 0, 0)",
        (question_id, retrievability),
    )


def test_mastery_semantics_with_fsrs(graph_db: Database) -> None:
    """批量重构后的掌握度语义回归：FSRS 可提取性优先（含 clamp），
    无则回退正确率，知识点=关联题平均，批量图构建与单点函数结果一致。"""
    ids = graph_db._ids  # type: ignore[attr-defined]
    # q2 无作答：写入 FSRS retrievability=0.45 → 走 FSRS 路径
    _set_retrievability(graph_db, ids["q2"], 0.45)
    # q3 有作答但 retrievability=0.0（falsy）→ 回退正确率 0/1 = 0.0
    _set_retrievability(graph_db, ids["q3"], 0.0)
    # q4 无作答：retrievability=1.7 → clamp 到 1.0
    _set_retrievability(graph_db, ids["q4"], 1.7)

    # 单点函数语义
    assert question_mastery(graph_db, ids["q1"]) == 1.0  # 2/2 正确率
    assert question_mastery(graph_db, ids["q2"]) == 0.45  # FSRS 优先
    assert question_mastery(graph_db, ids["q3"]) == 0.0  # falsy retrievability 回退
    assert question_mastery(graph_db, ids["q4"]) == 1.0  # clamp 1.7 → 1.0

    # 知识点 = 关联题掌握度平均
    assert knowledge_mastery(graph_db, ids["k_d"]) == 0.725  # (q1 1.0 + q2 0.45) / 2
    assert knowledge_mastery(graph_db, ids["k_m"]) == 0.225  # (q2 0.45 + q3 0.0) / 2
    assert knowledge_mastery(graph_db, ids["k_t"]) == 1.0  # 仅 q4
    # 无关联题的知识点 → 0.0
    orphan = knowledge_crud.create(graph_db, KnowledgeTag(name="无题知识点", category="其他"))
    assert knowledge_mastery(graph_db, orphan) == 0.0

    # 批量图构建结果与单点函数一致
    q_graph = build_question_graph(graph_db)
    assert q_graph.get_node(f"q{ids['q2']}").mastery == 0.45
    assert q_graph.get_node(f"q{ids['q4']}").mastery == 1.0
    k_graph = build_knowledge_graph(graph_db)
    assert k_graph.get_node(f"k{ids['k_d']}").mastery == 0.725
    assert k_graph.get_node(f"k{ids['k_m']}").mastery == 0.225


def test_mastery_color() -> None:
    assert mastery_color(0.9) == "#2A9D8F"  # 绿
    assert mastery_color(0.5) == "#E9C46A"  # 黄
    assert mastery_color(0.1) == "#E76F51"  # 红


def test_category_color_default() -> None:
    assert category_color("未知分类") == "#888888"
