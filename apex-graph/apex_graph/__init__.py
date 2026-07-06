"""apex-graph — Project Apex 知识图谱可视化。

把题库与知识点可视化为知识网络：图谱构建、Mermaid/交互式 HTML 渲染、
枢纽/孤岛/最短路径/中心性/社区检测分析、掌握度颜色编码。

典型用法::

    from apex_graph import build_question_graph, to_mermaid, find_hubs
    g = build_question_graph(db)
    print(to_mermaid(g))
    hubs = find_hubs(g)
"""

from __future__ import annotations

from .analysis import (
    betweenness,
    calculate_centrality,
    detect_communities,
    find_hubs,
    find_islands,
    find_shortest_path,
    graph_stats,
    isolated_nodes,
)
from .builder import (
    GraphFilter,
    build_combined_graph,
    build_knowledge_graph,
    build_question_graph,
    knowledge_mastery,
    question_mastery,
)
from .exceptions import (
    EmptyGraphError,
    GraphError,
    NoPathError,
    NodeNotFoundError,
    RendererNotAvailableError,
)
from .mermaid import to_mermaid, to_mindmap
from .models import (
    Community,
    Edge,
    GraphData,
    Node,
    NodeKind,
    category_color,
    mastery_color,
)
from .pyvis_renderer import save_html, to_html, to_pyvis_network

__all__ = [
    "Community",
    "Edge",
    "EmptyGraphError",
    "GraphData",
    "GraphError",
    "GraphFilter",
    "Node",
    "NodeKind",
    "NoPathError",
    "NodeNotFoundError",
    "RendererNotAvailableError",
    "betweenness",
    "build_combined_graph",
    "build_knowledge_graph",
    "build_question_graph",
    "calculate_centrality",
    "category_color",
    "detect_communities",
    "find_hubs",
    "find_islands",
    "find_shortest_path",
    "graph_stats",
    "isolated_nodes",
    "knowledge_mastery",
    "mastery_color",
    "question_mastery",
    "save_html",
    "to_html",
    "to_mermaid",
    "to_mindmap",
    "to_pyvis_network",
]

__version__ = "0.1.0"
