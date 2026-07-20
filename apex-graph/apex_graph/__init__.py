"""apex-graph — Project Apex 知识图谱构建与分析。

把题库与知识点组织为知识网络：图谱批量构建（常数条 SQL）、枢纽/孤立点/
社区检测分析、掌握度颜色编码。渲染由前端（D3）负责，本包只产出 GraphData。

典型用法::

    from apex_graph import build_question_graph, find_hubs
    g = build_question_graph(db)
    hubs = find_hubs(g)
"""

from __future__ import annotations

from .analysis import (
    detect_communities,
    find_hubs,
    graph_stats,
    isolated_nodes,
)
from .builder import (
    GraphFilter,
    build_combined_graph,
    build_knowledge_graph,
    build_question_graph,
    knowledge_masteries,
    knowledge_mastery,
    question_masteries,
    question_mastery,
)
from .exceptions import EmptyGraphError, GraphError
from .models import (
    Community,
    Edge,
    GraphData,
    Node,
    NodeKind,
    category_color,
    mastery_color,
    mastery_label,
)

__all__ = [
    "Community",
    "Edge",
    "EmptyGraphError",
    "GraphData",
    "GraphError",
    "GraphFilter",
    "Node",
    "NodeKind",
    "build_combined_graph",
    "build_knowledge_graph",
    "build_question_graph",
    "category_color",
    "detect_communities",
    "find_hubs",
    "graph_stats",
    "isolated_nodes",
    "knowledge_masteries",
    "knowledge_mastery",
    "mastery_color",
    "mastery_label",
    "question_masteries",
    "question_mastery",
]

__version__ = "0.1.0"
