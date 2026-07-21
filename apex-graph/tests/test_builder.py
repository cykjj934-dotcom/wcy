"""图谱构建测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.models import KnowledgeTag
from apex_graph import (
    NodeKind,
    build_knowledge_graph,
    category_color,
    knowledge_mastery,
    mastery_color,
    question_mastery,
)

# v8.2：题目图/混合图构建器已删（唯二消费方——力导向图端点与图论洞察——
# 随图谱页重构移除），本文件只回归知识点图与掌握度语义。


def test_build_knowledge_graph(graph_db: Database) -> None:
    g = build_knowledge_graph(graph_db)
    assert g.node_count == 3  # 3 个知识点
    assert all(n.kind is NodeKind.KNOWLEDGE for n in g.nodes)
    # 层级边：导数运算 -> 单调性
    assert any(e.edge_type == "hierarchy" for e in g.edges)


def test_knowledge_graph_filter(graph_db: Database) -> None:
    g = build_knowledge_graph(graph_db, category="三角函数")
    assert g.node_count == 1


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
    """掌握度语义回归：FSRS 可提取性优先（含 clamp），无则回退正确率，
    知识点=关联题平均，批量知识点图与单点函数结果一致。"""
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
    # 单点函数与批量知识点图一致（题目图构建器已删，单点断言在上方）
    k_graph = build_knowledge_graph(graph_db)
    assert k_graph.get_node(f"k{ids['k_d']}").mastery == 0.725
    assert k_graph.get_node(f"k{ids['k_m']}").mastery == 0.225


def test_mastery_color() -> None:
    assert mastery_color(0.9) == "#2A9D8F"  # 绿
    assert mastery_color(0.5) == "#E9C46A"  # 黄
    assert mastery_color(0.1) == "#E76F51"  # 红


def test_category_color_default() -> None:
    assert category_color("未知分类") == "#888888"
