"""apex-graph — 掌握度计算 + 知识点图谱（图谱页"掌握总览"的数据源）。

v8.2 起本包不再做图论分析（枢纽/孤岛/社区检测已删——对学生无可操作含义），
只保留两件事：
  * 掌握度批量计算（FSRS 可提取性优先，回退正确率），供图谱/先修链/周报共用；
  * build_knowledge_graph：知识点节点 + 先修/相关边，常数条 SQL。

典型用法::

    from apex_graph import build_knowledge_graph
    g = build_knowledge_graph(db)
"""

from __future__ import annotations

from .builder import (
    build_knowledge_graph,
    knowledge_masteries,
    knowledge_mastery,
    question_masteries,
    question_mastery,
)
from .exceptions import EmptyGraphError, GraphError
from .models import (
    Edge,
    GraphData,
    Node,
    NodeKind,
    category_color,
    mastery_color,
    mastery_label,
)

__all__ = [
    "Edge",
    "EmptyGraphError",
    "GraphData",
    "GraphError",
    "Node",
    "NodeKind",
    "build_knowledge_graph",
    "category_color",
    "knowledge_masteries",
    "knowledge_mastery",
    "mastery_color",
    "mastery_label",
    "question_masteries",
    "question_mastery",
]

__version__ = "0.2.0"
