"""知识图谱 API：三大模块——掌握总览 / 学习路径 / 补弱行动。

v8.2 定调（产品规划）：图谱页的使命是回答"我哪里弱、现在去练什么"，
不是展示图论。力导向图与图分析洞察（枢纽/孤岛/社区检测）已删——那套
对学生和老师都没有可操作含义；第三模块换成"补弱行动"，与练习页专项
面板共用同一份薄弱口径（practice_modules），全站只有一个"薄弱"定义。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_db

router = APIRouter(prefix="/knowledge-graph", tags=["knowledge-graph"])


@router.get("/mastery-tree")
def get_mastery_tree() -> dict[str, Any]:
    """掌握总览：按分类分组的知识点掌握度清单（弱项优先排序）。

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


@router.get("/prerequisites")
def get_prerequisites() -> dict[str, Any]:
    """学习路径：模块级先修链（人教A课程顺序）+ 真实掌握度 + "先补前置"建议。"""
    from apex_web.core.prereq import prerequisite_map

    return prerequisite_map(get_db())


@router.get("/weak-actions")
def get_weak_actions() -> dict[str, Any]:
    """补弱行动：可直接执行的补弱清单 + 今日待办入口。

    薄弱小模块与练习页专项面板同源（practice_modules，近 90 天正确率
    Laplace 平滑）——全站只有一个"薄弱"口径，图谱页看到的和专项训练
    优先出的完全一致。每项都能一键跳到对应专项训练。
    """
    from apex_web.core.practice import practice_modules
    from apex_web.core.util import safe_call

    db = get_db()
    weak: list[dict[str, Any]] = []
    for m in practice_modules(db)["modules"]:
        for s in m["subs"]:
            if s.get("weak"):
                weak.append({
                    "category": m["category"], "name": s["name"],
                    "accuracy": s["accuracy"], "attempts": s["attempts"],
                    "total": s["total"],
                })
    weak.sort(key=lambda w: w["accuracy"] if w["accuracy"] is not None else 1.0)

    def _due() -> int:
        from apex_db.crud import memory as memory_crud
        return memory_crud.count_due(db)

    def _mistakes() -> int:
        import apex_mistakes
        return len(apex_mistakes.mistake_question_ids(db))

    return {
        "weak_subs": weak[:8],
        "due_reviews": safe_call(_due, 0),
        "mistakes_pending": safe_call(_mistakes, 0),
    }
