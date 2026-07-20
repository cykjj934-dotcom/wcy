"""apex-graph 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import networkx as nx


class NodeKind(str, Enum):
    """节点类型。"""

    QUESTION = "question"
    KNOWLEDGE = "knowledge"


# 一级分类配色。
CATEGORY_COLORS: dict[str, str] = {
    "函数": "#E63946", "三角函数": "#F77F00", "数列": "#FCBF49",
    "不等式": "#90BE6D", "立体几何": "#43AA8B", "解析几何": "#4D908E",
    "概率统计": "#577590", "导数": "#277DA1", "向量": "#9B5DE5",
    "集合与逻辑": "#F15BB5",
}
_DEFAULT_COLOR = "#888888"

# 掌握度配色（绿=掌握，黄=一般，红=薄弱）。
MASTERY_GOOD = "#2A9D8F"
MASTERY_MEDIUM = "#E9C46A"
MASTERY_WEAK = "#E76F51"


def category_color(category: str) -> str:
    """返回某一级分类的颜色。"""
    return CATEGORY_COLORS.get(category, _DEFAULT_COLOR)


def mastery_color(mastery: float) -> str:
    """根据掌握度 0-1 返回颜色（绿/黄/红）。"""
    if mastery >= 0.7:
        return MASTERY_GOOD
    if mastery >= 0.4:
        return MASTERY_MEDIUM
    return MASTERY_WEAK


def mastery_label(mastery: float) -> str:
    """掌握度文案（与颜色同一套阈值，前端不要自己再硬编码阈值）。"""
    if mastery >= 0.7:
        return "掌握"
    if mastery >= 0.4:
        return "一般"
    return "薄弱"


@dataclass(slots=True)
class Node:
    """图谱节点。"""

    id: str  # 全局唯一，如 'q1' / 'k3'
    label: str
    kind: NodeKind
    size: float = 10.0
    color: str = _DEFAULT_COLOR
    category: str = ""
    mastery: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Edge:
    """图谱边。"""

    source: str
    target: str
    weight: float = 1.0
    label: str = ""
    edge_type: str = ""


@dataclass(slots=True)
class GraphData:
    """图谱数据（节点 + 边）。"""

    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    _index: dict[str, Node] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._index = {n.id: n for n in self.nodes}

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        return len(self.edges)

    def node_ids(self) -> set[str]:
        return set(self._index)

    def get_node(self, node_id: str) -> Node | None:
        return self._index.get(node_id)

    def to_networkx(self) -> nx.Graph:
        """转换为无向 networkx 图（用于分析）。"""
        g = nx.Graph()
        for n in self.nodes:
            g.add_node(n.id, label=n.label, kind=n.kind.value, size=n.size,
                       color=n.color, category=n.category, mastery=n.mastery)
        for e in self.edges:
            g.add_edge(e.source, e.target, weight=e.weight, label=e.label,
                       edge_type=e.edge_type)
        return g


@dataclass(slots=True)
class Community:
    """社区检测结果（一个知识聚类）。"""

    id: int
    node_ids: list[str]
    label: str = ""

    @property
    def size(self) -> int:
        return len(self.node_ids)
