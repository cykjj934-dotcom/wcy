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
async def get_mastery_tree() -> dict[str, Any]:
    """按分类分组的知识点掌握度清单（弱项优先排序）——主视图，比力导向图更直接可操作。"""
    from apex_graph import build_knowledge_graph

    db = get_db()
    graph = build_knowledge_graph(db)

    groups: dict[str, list[dict[str, Any]]] = {}
    for n in graph.nodes:
        groups.setdefault(n.category or "其他", []).append({
            "id": n.id,
            "name": n.label,
            "mastery": n.mastery if n.mastery is not None else 0.0,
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
            "point_count": len(points),
            "points": points,
        })
    categories.sort(key=lambda c: c["avg_mastery"])

    return {"categories": categories}


@router.get("/")
async def get_knowledge_graph(category: str | None = Query(None)) -> dict[str, Any]:
    """题目 + 知识点混合图谱，供前端力导向图渲染。"""
    from apex_graph import GraphFilter, build_combined_graph, graph_stats

    db = get_db()
    flt = GraphFilter(category=category) if category else None
    graph = build_combined_graph(db, flt)

    return {
        "nodes": [dataclasses.asdict(n) for n in graph.nodes],
        "links": [dataclasses.asdict(e) for e in graph.edges],
        "stats": graph_stats(graph),
    }


@router.get("/prerequisites")
async def get_prerequisites() -> dict[str, Any]:
    """模块级先修链（人教A课程顺序）+ 真实掌握度 + "先补前置"建议。"""
    from apex_web.core.prereq import prerequisite_map

    return prerequisite_map(get_db())


@router.get("/insights")
async def get_knowledge_graph_insights(top: int = Query(5, ge=1, le=20)) -> dict[str, Any]:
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
