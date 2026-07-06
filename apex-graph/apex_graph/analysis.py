"""图谱分析：枢纽、孤岛、最短路径、中心性、社区检测（基于 networkx）。"""

from __future__ import annotations

import networkx as nx

from .exceptions import EmptyGraphError, NoPathError, NodeNotFoundError
from .models import Community, GraphData, Node


def _graph_of(data: GraphData | nx.Graph) -> nx.Graph:
    return data if isinstance(data, nx.Graph) else data.to_networkx()


def find_hubs(data: GraphData, *, top: int = 5) -> list[Node]:
    """找出连接最多的枢纽节点（按度中心性排序）。

    Args:
        data: 图谱数据。
        top: 返回前 N 个。

    Returns:
        枢纽节点列表（按连接度降序）。
    """
    g = _graph_of(data)
    if g.number_of_nodes() == 0:
        return []
    degrees = sorted(g.degree, key=lambda x: x[1], reverse=True)
    id_to_node = {n.id: n for n in data.nodes}
    return [id_to_node[nid] for nid, deg in degrees[:top] if deg > 0 and nid in id_to_node]


def find_islands(data: GraphData) -> list[list[Node]]:
    """找出孤立的知识岛：每个连通分量作为一个岛，孤立点也算独立岛。

    Returns:
        岛列表，每个岛是一组节点（按岛大小升序，孤立点在前）。
    """
    g = _graph_of(data)
    id_to_node = {n.id: n for n in data.nodes}
    components = list(nx.connected_components(g))
    islands = [
        [id_to_node[nid] for nid in comp if nid in id_to_node]
        for comp in components
    ]
    islands.sort(key=len)
    return islands


def isolated_nodes(data: GraphData) -> list[Node]:
    """返回完全没有连接的孤立节点。"""
    g = _graph_of(data)
    id_to_node = {n.id: n for n in data.nodes}
    return [id_to_node[nid] for nid in nx.isolates(g) if nid in id_to_node]


def find_shortest_path(data: GraphData, from_id: str, to_id: str) -> list[Node]:
    """两节点之间的最短路径。

    Args:
        data: 图谱数据。
        from_id, to_id: 起止节点 id。

    Returns:
        路径上的节点列表（含起止）。

    Raises:
        NodeNotFoundError: 节点不存在。
        NoPathError: 不连通。
    """
    g = _graph_of(data)
    if from_id not in g:
        raise NodeNotFoundError(f"节点不存在：{from_id}")
    if to_id not in g:
        raise NodeNotFoundError(f"节点不存在：{to_id}")
    try:
        path_ids = nx.shortest_path(g, from_id, to_id)
    except nx.NetworkXNoPath as exc:
        raise NoPathError(f"{from_id} 与 {to_id} 之间没有路径。") from exc
    id_to_node = {n.id: n for n in data.nodes}
    return [id_to_node[nid] for nid in path_ids if nid in id_to_node]


def calculate_centrality(data: GraphData, node_id: str) -> float:
    """计算节点的（度）中心性 0-1。

    Raises:
        NodeNotFoundError: 节点不存在。
    """
    g = _graph_of(data)
    if node_id not in g:
        raise NodeNotFoundError(f"节点不存在：{node_id}")
    if g.number_of_nodes() <= 1:
        return 0.0
    return round(nx.degree_centrality(g)[node_id], 4)


def betweenness(data: GraphData) -> dict[str, float]:
    """返回所有节点的介数中心性（衡量桥梁作用）。"""
    g = _graph_of(data)
    if g.number_of_nodes() == 0:
        return {}
    return {k: round(v, 4) for k, v in nx.betweenness_centrality(g).items()}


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
    id_to_node = {n.id: n for n in data.nodes}
    cats: dict[str, int] = {}
    for nid in node_ids:
        node = id_to_node.get(nid)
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
