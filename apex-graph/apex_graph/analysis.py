"""图谱分析：枢纽、孤立节点、社区检测、整体统计（基于 networkx）。"""

from __future__ import annotations

import networkx as nx

from .exceptions import EmptyGraphError
from .models import Community, GraphData, Node


def _graph_of(data: GraphData) -> nx.Graph:
    return data.to_networkx()


def find_hubs(data: GraphData, *, top: int = 5) -> list[Node]:
    """找出连接最强的枢纽节点（按边权加权的度中心性排序）。

    Args:
        data: 图谱数据。
        top: 返回前 N 个。

    Returns:
        枢纽节点列表（按加权连接度降序）。
    """
    g = _graph_of(data)
    if g.number_of_nodes() == 0:
        return []
    degrees = sorted(g.degree(weight="weight"), key=lambda x: x[1], reverse=True)
    return [node for nid, deg in degrees[:top] if deg > 0 and (node := data.get_node(nid))]


def isolated_nodes(data: GraphData) -> list[Node]:
    """返回完全没有连接的孤立节点。"""
    g = _graph_of(data)
    return [node for nid in nx.isolates(g) if (node := data.get_node(nid))]


def detect_communities(data: GraphData) -> list[Community]:
    """社区检测（贪心模块度最大化），把知识聚成簇。

    Returns:
        :class:`Community` 列表（按社区大小降序）。

    Raises:
        EmptyGraphError: 图为空。
    """
    g = _graph_of(data)
    if g.number_of_nodes() == 0:
        raise EmptyGraphError("空图无法做社区检测。")
    if g.number_of_edges() == 0:
        # 无边时每个节点自成一个社区。
        return [
            Community(i, [n], _community_label(data, [n]))
            for i, n in enumerate(g.nodes)
        ]
    groups = nx.community.greedy_modularity_communities(g)
    communities = [
        Community(i, sorted(group), _community_label(data, list(group)))
        for i, group in enumerate(groups)
    ]
    communities.sort(key=lambda c: c.size, reverse=True)
    return communities


def _community_label(data: GraphData, node_ids: list[str]) -> str:
    """用社区内最常见的分类作为社区标签。"""
    cats: dict[str, int] = {}
    for nid in node_ids:
        node = data.get_node(nid)
        if node and node.category:
            cats[node.category] = cats.get(node.category, 0) + 1
    if not cats:
        return f"聚类({len(node_ids)})"
    return max(cats, key=lambda c: cats[c])


def graph_stats(data: GraphData) -> dict[str, object]:
    """图谱整体统计：节点/边数、连通分量数、平均度、密度。"""
    g = _graph_of(data)
    n = g.number_of_nodes()
    return {
        "nodes": n,
        "edges": g.number_of_edges(),
        "components": nx.number_connected_components(g) if n else 0,
        "avg_degree": round(sum(d for _, d in g.degree) / n, 4) if n else 0.0,
        "density": round(nx.density(g), 4) if n else 0.0,
        "isolated": len(list(nx.isolates(g))),
    }
