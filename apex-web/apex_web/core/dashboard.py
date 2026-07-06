"""Dashboard 核心逻辑（从 apex-ui Streamlit 解耦）。"""

from __future__ import annotations

from typing import Any

from apex_db import Database

from .util import safe_call


def learning_analytics(db: Database, xp_goal: int = 100) -> dict[str, Any]:
    xp_goal = max(1, xp_goal)
    from apex_db.crud import gamify, questions as questions_crud

    stats = safe_call(lambda: gamify.get_stats(db), None)
    weight_rows = safe_call(
        lambda: db.query_all("SELECT name, importance FROM knowledge_tags WHERE parent_id IS NULL"),
        [],
    )
    weights = {r["name"]: float(r["importance"] or 0.5) for r in weight_rows}

    stat_rows = safe_call(
        lambda: db.query_all(
            "SELECT q.category AS cat, COUNT(*) AS total, "
            "SUM(CASE WHEN a.is_correct THEN 1 ELSE 0 END) AS correct "
            "FROM attempts a JOIN questions q ON a.question_id = q.id "
            "GROUP BY q.category"
        ),
        [],
    )
    stat = {r["cat"]: (int(r["total"]), int(r["correct"] or 0)) for r in stat_rows if r["cat"]}

    modules = []
    for cat in set(weights) | set(stat):
        total, correct = stat.get(cat, (0, 0))
        accuracy = (correct / total) if total else None
        weight = weights.get(cat, 0.5)
        gap = 1.0 - (accuracy if accuracy is not None else 0.5)
        modules.append({
            "category": cat,
            "attempts": total,
            "correct": correct,
            "accuracy": accuracy,
            "weight": round(weight, 2),
            "priority": round(weight * gap, 3),
        })
    modules.sort(key=lambda m: m["priority"], reverse=True)

    cause_rows = safe_call(
        lambda: db.query_all(
            "SELECT mistake_type AS t, COUNT(*) AS c FROM attempts "
            "WHERE is_correct = 0 AND mistake_type IS NOT NULL AND mistake_type != '' "
            "GROUP BY mistake_type ORDER BY c DESC"
        ),
        [],
    )
    causes = [{"type": r["t"], "count": int(r["c"])} for r in cause_rows]

    top_rows = safe_call(
        lambda: db.query_all(
            "SELECT q.id AS id, q.content AS content, COUNT(*) AS wrong "
            "FROM attempts a JOIN questions q ON a.question_id = q.id "
            "WHERE a.is_correct = 0 GROUP BY q.id ORDER BY wrong DESC LIMIT 5"
        ),
        [],
    )
    top_mistakes = [
        {"id": r["id"], "content": r["content"], "wrong": int(r["wrong"])} for r in top_rows
    ]

    recoverable = round(100.0 * sum(m["priority"] for m in modules) / max(1, len(modules)), 1)
    weakest = modules[0]["category"] if modules else None

    # 新增：IRT 能力值 + BKT 掌握度（供前端展示自适应进度）
    try:
        ability_row = db.query_one("SELECT theta, total_questions FROM user_ability ORDER BY id DESC LIMIT 1")
        ability = None
        if ability_row:
            ability = {
                "theta": round(float(ability_row["theta"]), 4),
                "total_questions": int(ability_row["total_questions"]),
            }
    except Exception:
        ability = None

    try:
        mastery_rows = db.query_all(
            "SELECT kp.name,uks.p_mastered "
            "FROM user_knowledge_states uks "
            "JOIN knowledge_points kp ON kp.id = uks.knowledge_point_id "
            "ORDER BY uks.p_mastered ASC LIMIT 5"
        )
        top_weak_kps = []
        if mastery_rows:
            for r in mastery_rows:
                top_weak_kps.append({"name": r["name"], "p_mastered": round(float(r["p_mastered"]), 3)})
    except Exception:
        top_weak_kps = []

    return {
        "today_xp": getattr(stats, "today_xp", 0),
        "xp_goal": xp_goal,
        "today_questions": getattr(stats, "today_questions", 0),
        "streak": getattr(stats, "current_streak", 0),
        "level": getattr(stats, "level", 1),
        "total_xp": getattr(stats, "total_xp", 0),
        "total_questions": safe_call(lambda: questions_crud.count_all(db), 0),
        "total_correct": getattr(stats, "total_correct", 0),
        "modules": modules,
        "causes": causes,
        "top_mistakes": top_mistakes,
        "recoverable_score": recoverable,
        "weakest": weakest,
        "ability": ability,  # IRT θ 能力值
        "top_weak_knowledge": top_weak_kps,  # BKT 最低掌握度知识点
    }
