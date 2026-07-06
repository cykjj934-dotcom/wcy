"""三维动态知识图谱（复用 apex-graph）。

把知识点掌握程度生成交互式知识图谱：节点大小=重要度、颜色=掌握度（红→黄→绿）、
连线=关联，力导向布局自然聚类。薄弱节点可联动 :mod:`weak_point` 推送经典母题。
"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database
from apex_graph import (
    GraphData,
    build_knowledge_graph,
    save_html,
    to_html,
    to_mermaid,
)
from apex_graph.models import Node

from .models import WeakPointPush
from .weak_point import push_for_weak_points

WEAK_THRESHOLD = 0.60


def build_mastery_graph(db: Database, *, category: str | None = None) -> GraphData:
    """构建带掌握度着色的知识图谱。"""
    return build_knowledge_graph(db, category=category)


def render_graph_html(
    db: Database, *, category: str | None = None, title: str = "三维动态知识图谱"
) -> str:
    """渲染交互式 HTML（力导向、掌握度配色、可缩放平移）。"""
    return to_html(build_mastery_graph(db, category=category), title=title)


def render_graph_mermaid(db: Database, *, category: str | None = None) -> str:
    """渲染 Mermaid 图谱源码。"""
    return to_mermaid(build_mastery_graph(db, category=category))


def save_graph_html(
    db: Database, path: Path | str, *, category: str | None = None, title: str = "三维动态知识图谱"
) -> Path:
    """渲染并保存知识图谱 HTML 文件。"""
    return save_html(build_mastery_graph(db, category=category), path, title=title)


def weak_nodes(graph: GraphData, *, threshold: float = WEAK_THRESHOLD) -> list[Node]:
    """图谱中掌握度低于阈值的薄弱节点（最薄弱在前）。"""
    nodes = [n for n in graph.nodes if n.mastery is not None and n.mastery < threshold]
    return sorted(nodes, key=lambda n: n.mastery or 0.0)


def graph_with_pushes(
    db: Database, *, category: str | None = None, top: int = 5
) -> tuple[GraphData, list[WeakPointPush]]:
    """返回知识图谱 + 薄弱节点的练习推送（一站式）。"""
    graph = build_mastery_graph(db, category=category)
    pushes = push_for_weak_points(db, top=top)
    return graph, pushes


def graph_summary(db: Database, *, category: str | None = None) -> dict[str, int]:
    """图谱掌握度概览：红/黄/绿节点各多少。"""
    graph = build_mastery_graph(db, category=category)
    summary = {"red": 0, "yellow": 0, "green": 0, "unknown": 0}
    for n in graph.nodes:
        if n.mastery is None:
            summary["unknown"] += 1
        elif n.mastery < WEAK_THRESHOLD:
            summary["red"] += 1
        elif n.mastery < 0.80:
            summary["yellow"] += 1
        else:
            summary["green"] += 1
    return summary
