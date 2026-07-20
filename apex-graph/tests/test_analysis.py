"""图谱分析测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_graph import (
    EmptyGraphError,
    build_question_graph,
    detect_communities,
    find_hubs,
    graph_stats,
    isolated_nodes,
)
from apex_graph.models import Edge, GraphData, Node, NodeKind


def test_find_hubs(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    hubs = find_hubs(g, top=2)
    assert hubs
    # q1 和 q3 各连 2 条，是枢纽
    hub_ids = {h.id for h in hubs}
    assert f"q{ids['q1']}" in hub_ids or f"q{ids['q3']}" in hub_ids


def test_isolated_nodes(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    iso = isolated_nodes(g)
    assert len(iso) == 1
    assert iso[0].id == f"q{ids['q4']}"


def test_detect_communities(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    communities = detect_communities(g)
    assert communities
    # 至少能区分导数簇与孤立题
    assert len(communities) >= 2


def test_detect_communities_empty() -> None:
    with pytest.raises(EmptyGraphError):
        detect_communities(GraphData([], []))


def test_detect_communities_no_edges() -> None:
    g = GraphData([Node("a", "A", NodeKind.QUESTION), Node("b", "B", NodeKind.QUESTION)], [])
    communities = detect_communities(g)
    assert len(communities) == 2  # 每个节点自成社区


def test_graph_stats(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    stats = graph_stats(g)
    assert stats["nodes"] == 4
    assert stats["edges"] == 3
    assert stats["isolated"] == 1
    assert stats["components"] == 2


def test_find_hubs_empty() -> None:
    assert find_hubs(GraphData([], [])) == []


def test_find_hubs_weighted() -> None:
    """枢纽按边权加权度排序：两条强边应胜过三条弱边。"""
    nodes = [Node(c, c, NodeKind.QUESTION) for c in "abcd"]
    edges = [
        Edge("a", "b", weight=0.9),
        Edge("a", "c", weight=0.9),
        Edge("d", "b", weight=0.1),
        Edge("d", "c", weight=0.1),
        Edge("d", "a", weight=0.1),
    ]
    hubs = find_hubs(GraphData(nodes, edges), top=1)
    # 未加权时 d（3 条边）第一；加权后 a（1.9）第一
    assert hubs[0].id == "a"
