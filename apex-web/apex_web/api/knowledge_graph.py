"""知识图谱 API：题目/知识点混合图谱 + 图分析洞察。

真正的图构建与分析全部由 apex-graph 完成（networkx 驱动：枢纽/孤岛/社区检测），
薄弱点→推荐练习由 apex-review-engine 提供，本文件只做序列化与组装。
"""

from __future__ import annotations

import dataclasses
from typing import Any

from fastapi import APIRouter, Query

from .context import get_db

router = APIRouter(prefix="/knowledge-graph", tags=["knowledge-graph"])


@router.get("/mastery-tree")
def get_mastery_tree() -> dict[str, Any]:
    """按分类分组的知识点掌握度清单（弱项优先排序）——主视图，比力导向图更直接可操作。

    每个知识点/分类都带后端统一口径的 color 和 label（掌握/一般/薄弱），
    前端零阈值硬编码。
    """
    from apex_graph import build_knowledge_graph, mastery_color, mastery_label

    db = get_db()
    graph = build_knowledge_graph(db)

    groups: dict[str, list[dict[str, Any]]] = {}
    for n in graph.nodes:
        mastery = n.mastery if n.mastery is not None else 0.0
        groups.setdefault(n.category or "其他", []).append({
            "id": n.id,
            "name": n.label,
            "mastery": mastery,
            "label": mastery_label(mastery),
            "question_count": n.meta.get("question_count", 0),
            "color": n.color,
        })

    categories = []
    for cat, points in groups.items():
        points.sort(key=lambda p: p["mastery"])
        avg_mastery = sum(p["mastery"] for p in points) / len(points) if points else 0.0
        categories.append({
            "category": cat,
            "avg_mastery": round(avg_mastery, 4),
            "label": mastery_label(avg_mastery),
            "color": mastery_color(avg_mastery),
            "point_count": len(points),
            "points": points,
        })
    categories.sort(key=lambda c: c["avg_mastery"])

    # 整体概览（阈值只在后端 mastery_color/mastery_label 一处定义，前端零硬编码）
    total_points = sum(c["point_count"] for c in categories)
    avg_all = (sum(c["avg_mastery"] * c["point_count"] for c in categories) / total_points
               if total_points else 0.0)
    overall = {
        "avg_mastery": round(avg_all, 4),
        "label": mastery_label(avg_all),
        "color": mastery_color(avg_all),
        "total_points": total_points,
        "category_count": len(categories),
        "strong_count": sum(1 for c in categories if c["label"] == "掌握"),
        "weak_count": sum(1 for c in categories if c["label"] == "薄弱"),
    }

    return {"categories": categories, "overall": overall}


@router.get("/")
def get_knowledge_graph(category: str | None = Query(None)) -> dict[str, Any]:
    """题目 + 知识点混合图谱，供前端力导向图渲染。

    每个节点附带 mastery_color / mastery_label（后端统一阈值），前端直接用。
    """
    from apex_graph import GraphFilter, build_combined_graph, graph_stats, mastery_color, mastery_label

    db = get_db()
    flt = GraphFilter(category=category) if category else None
    graph = build_combined_graph(db, flt)

    nodes = []
    for n in graph.nodes:
        d = dataclasses.asdict(n)
        d["mastery_color"] = mastery_color(n.mastery) if n.mastery is not None else None
        d["mastery_label"] = mastery_label(n.mastery) if n.mastery is not None else None
        nodes.append(d)

    return {
        "nodes": nodes,
        "links": [dataclasses.asdict(e) for e in graph.edges],
        "stats": graph_stats(graph),
    }


@router.get("/prerequisites")
def get_prerequisites() -> dict[str, Any]:
    """模块级先修链（人教A课程顺序）+ 真实掌握度 + "先补前置"建议。"""
    from apex_web.core.prereq import prerequisite_map

    return prerequisite_map(get_db())


@router.get("/insights")
def get_knowledge_graph_insights(top: int = Query(5, ge=1, le=20)) -> dict[str, Any]:
    """图分析洞察：枢纽节点、孤立节点、知识聚类、薄弱知识点推荐练习。"""
    from apex_graph import build_combined_graph, detect_communities, find_hubs, isolated_nodes
    from apex_graph.exceptions import GraphError
    from apex_review_engine.weak_point import push_for_weak_points

    db = get_db()
    graph = build_combined_graph(db)

    hubs = find_hubs(graph, top=top)
    isolated = isolated_nodes(graph)
    try:
        communities = sorted(detect_communities(graph), key=lambda c: c.size, reverse=True)
        communities = [c for c in communities if c.size > 1][:top]
    except GraphError:
        communities = []
    pushes = push_for_weak_points(db, top=top)

    return {
        "hubs": [dataclasses.asdict(n) for n in hubs],
        "isolated": [dataclasses.asdict(n) for n in isolated[:20]],
        "isolated_count": len(isolated),
        "communities": [{"id": c.id, "label": c.label, "size": c.size} for c in communities],
        "weak_points": [p.to_dict() for p in pushes],
    }
