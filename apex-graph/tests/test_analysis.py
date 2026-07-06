"""图谱分析测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_graph import (
    EmptyGraphError,
    NoPathError,
    NodeNotFoundError,
    build_question_graph,
    calculate_centrality,
    detect_communities,
    find_hubs,
    find_islands,
    find_shortest_path,
    graph_stats,
    isolated_nodes,
)
from apex_graph.analysis import betweenness
from apex_graph.models import GraphData, Node, NodeKind, Edge


def test_find_hubs(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    hubs = find_hubs(g, top=2)
    assert hubs
    # q1 和 q3 各连 2 条，是枢纽
    hub_ids = {h.id for h in hubs}
    assert f"q{ids['q1']}" in hub_ids or f"q{ids['q3']}" in hub_ids


def test_find_islands(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    islands = find_islands(g)
    # q4 孤立成岛，q1-q2-q3 一个岛
    sizes = sorted(len(i) for i in islands)
    assert sizes == [1, 3]


def test_isolated_nodes(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    iso = isolated_nodes(g)
    assert len(iso) == 1
    assert iso[0].id == f"q{ids['q4']}"


def test_shortest_path(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    path = find_shortest_path(g, f"q{ids['q1']}", f"q{ids['q3']}")
    # q1 直接连 q3
    assert len(path) == 2
    assert path[0].id == f"q{ids['q1']}"
    assert path[-1].id == f"q{ids['q3']}"


def test_shortest_path_no_path(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    with pytest.raises(NoPathError):
        find_shortest_path(g, f"q{ids['q1']}", f"q{ids['q4']}")  # q4 孤立


def test_shortest_path_missing_node(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    with pytest.raises(NodeNotFoundError):
        find_shortest_path(g, "q999", "q1")


def test_calculate_centrality(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    ids = graph_db._ids  # type: ignore[attr-defined]
    c1 = calculate_centrality(g, f"q{ids['q1']}")
    c4 = calculate_centrality(g, f"q{ids['q4']}")
    assert c1 > c4  # 枢纽中心性更高
    assert c4 == 0.0  # 孤立节点


def test_centrality_missing_node(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    with pytest.raises(NodeNotFoundError):
        calculate_centrality(g, "nope")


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


def test_betweenness(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    bt = betweenness(g)
    assert all(0.0 <= v <= 1.0 for v in bt.values())


def test_graph_stats(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    stats = graph_stats(g)
    assert stats["nodes"] == 4
    assert stats["edges"] == 3
    assert stats["isolated"] == 1
    assert stats["components"] == 2


def test_find_hubs_empty() -> None:
    assert find_hubs(GraphData([], [])) == []
