"""Mermaid 图谱渲染（适合嵌入 Markdown/文档）。"""

from __future__ import annotations

import re

from .models import GraphData

# 方向。
_DIRECTIONS = {"TD", "TB", "LR", "RL", "BT"}


def _safe_label(text: str) -> str:
    """转义 Mermaid 标签中的特殊字符。"""
    text = " ".join((text or "").split())
    text = text.replace('"', "'").replace("[", "(").replace("]", ")")
    text = re.sub(r"[{}|<>]", "", text)
    return text[:30]


def _sanitize_class(name: str) -> str:
    """把分类名转为合法的 classDef 名（仅字母数字下划线）。"""
    return "cat_" + re.sub(r"\W", "_", name) if name else "cat_default"


def to_mermaid(
    data: GraphData, *, direction: str = "TD", with_styles: bool = True
) -> str:
    """渲染为 Mermaid flowchart 源码。

    Args:
        data: 图谱数据。
        direction: 布局方向（TD/LR/...）。
        with_styles: 是否输出按分类着色的 classDef。

    Returns:
        Mermaid 源码字符串。

    Examples:
        >>> from apex_graph.models import GraphData, Node, NodeKind
        >>> g = GraphData([Node("q1", "题A", NodeKind.QUESTION, category="导数")], [])
        >>> "graph TD" in to_mermaid(g)
        True
    """
    direction = direction.upper()
    if direction not in _DIRECTIONS:
        direction = "TD"

    lines = [f"graph {direction}"]
    categories: dict[str, str] = {}

    for n in data.nodes:
        shape_open, shape_close = ("([", "])") if n.kind.value == "knowledge" else ("[\"", "\"]")
        if n.kind.value == "knowledge":
            lines.append(f'    {n.id}(["{_safe_label(n.label)}"])')
        else:
            lines.append(f'    {n.id}["{_safe_label(n.label)}"]')
        if n.category:
            categories[n.category] = n.color

    for e in data.edges:
        label = _safe_label(e.label)
        if label:
            lines.append(f"    {e.source} -->|{label}| {e.target}")
        else:
            lines.append(f"    {e.source} --> {e.target}")

    if with_styles and categories:
        for cat, color in categories.items():
            cls = _sanitize_class(cat)
            lines.append(f"    classDef {cls} fill:{color},color:#fff,stroke:#333")
        for n in data.nodes:
            if n.category:
                lines.append(f"    class {n.id} {_sanitize_class(n.category)}")

    return "\n".join(lines)


def to_mindmap(data: GraphData, *, root_label: str = "知识网络") -> str:
    """渲染为 Mermaid mindmap（以连接最多的节点为中心做 BFS 树）。

    Args:
        data: 图谱数据。
        root_label: 根节点标签。

    Returns:
        Mermaid mindmap 源码。
    """
    lines = ["mindmap", f"  root(({_safe_label(root_label)}))"]
    if not data.nodes:
        return "\n".join(lines)

    # 邻接表 + 选度最高的节点作中心。
    adj: dict[str, list[str]] = {n.id: [] for n in data.nodes}
    for e in data.edges:
        if e.source in adj and e.target in adj:
            adj[e.source].append(e.target)
            adj[e.target].append(e.source)
    id_to_label = {n.id: _safe_label(n.label) for n in data.nodes}
    center = max(adj, key=lambda k: len(adj[k]))

    # BFS 限制深度 2，避免过宽。
    visited = {center}
    lines.append(f"    {id_to_label[center]}")
    for child in adj[center]:
        if child in visited:
            continue
        visited.add(child)
        lines.append(f"      {id_to_label[child]}")
        for gchild in adj[child]:
            if gchild not in visited:
                visited.add(gchild)
                lines.append(f"        {id_to_label[gchild]}")
    return "\n".join(lines)
