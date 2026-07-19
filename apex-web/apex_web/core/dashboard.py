"""Dashboard 核心逻辑（从 apex-ui Streamlit 解耦）。"""

from __future__ import annotations

import datetime as _dt
from typing import Any

from apex_db import Database

from .util import safe_call

# 高考固定在每年 6 月 7-8 日
_GAOKAO_MONTH_DAY = (6, 7)
# 年级 → 距离本学年高考的年数（"本学年高考"= 最近的下一个 6 月 7 日对应高三应届）
_GRADE_OFFSET = {"高三": 0, "高二下": 1, "高二上": 1, "高一下": 2, "高一上": 2}


def auto_gaokao_year(grade: str | None) -> int:
    """按年级推算高考年份：高三 → 最近的一届，高一 → 两届之后。"""
    today = _dt.date.today()
    # 6 月 8 日（含）前：本届高考在今年；之后新学年，下届在明年
    base = today.year if (today.month, today.day) <= (6, 8) else today.year + 1
    return base + _GRADE_OFFSET.get((grade or "高三").strip(), 0)


def gaokao_countdown(db: Database, grade: str | None) -> dict[str, Any]:
    """目标考试倒计时。

    优先级：机构品牌配置的目标考试（brand:exam_date，B 端白标可改成
    专升本/成考等任意考试）→ 用户设置（pref gaokao_year）→ 按年级自动推算高考。
    """
    from . import user_settings

    # 机构级目标考试（白标）：管理员在品牌设置里配置，全员生效
    brand = safe_call(_brand_exam, None)
    if brand is not None:
        return brand

    pref_year = int(user_settings.get_pref(db, "gaokao_year", 0) or 0)
    auto_year = auto_gaokao_year(grade)
    year = pref_year if pref_year >= _dt.date.today().year else auto_year
    exam_date = _dt.date(year, *_GAOKAO_MONTH_DAY)
    if exam_date < _dt.date.today():
        # 设置的年份已过：滚到自动推算值，避免显示负数天
        year = auto_year
        exam_date = _dt.date(year, *_GAOKAO_MONTH_DAY)
    return {
        "year": year,
        "date": exam_date.isoformat(),
        "days_left": (exam_date - _dt.date.today()).days,
        "is_auto": pref_year < _dt.date.today().year,
        "exam_name": "高考",
    }


def _brand_exam() -> dict[str, Any] | None:
    """品牌配置了未过期的考试日期时返回倒计时；否则 None 走默认逻辑。

    品牌配置在主库（全员共享），故这里必须用 get_main_db 而非当前用户库。
    """
    from apex_web.api.context import get_main_db

    from .branding import get_branding

    brand = get_branding(get_main_db())
    date_str = (brand.get("exam_date") or "").strip()
    if not date_str:
        return None
    exam_date = _dt.date.fromisoformat(date_str)
    if exam_date < _dt.date.today():
        return None  # 配置的考试已过：回落默认逻辑，管理员该更新配置了
    return {
        "year": exam_date.year,
        "date": exam_date.isoformat(),
        "days_left": (exam_date - _dt.date.today()).days,
        "is_auto": False,
        "exam_name": brand.get("exam_name") or "高考",
    }


def today_plan(db: Database) -> dict[str, Any]:
    """结构化「今日学习计划」：回答"我现在该做什么"。

    四个块（有则出，无则略）：到期复习 → 错题重练 → 薄弱专项 → 新题保量。
    目标量与完成量全部来自真实数据（FSRS 到期数 / 今日作答记录），纯统计无 AI。
    """
    from apex_db.crud import memory as memory_crud

    today_start = _dt.date.today().isoformat()
    blocks: list[dict[str, Any]] = []

    # 今日已做题目（按题目分类聚合，供各块 done 计数）
    todays = safe_call(lambda: db.query_all(
        "SELECT a.question_id, a.is_correct, q.category "
        "FROM attempts a JOIN questions q ON q.id = a.question_id "
        "WHERE a.created_at >= ?", (today_start,)), [])
    done_total = len(todays)
    done_qids = {r["question_id"] for r in todays}

    # 1) 到期复习（FSRS）
    due_count = safe_call(lambda: memory_crud.count_due(db), 0)
    reviewed_today = safe_call(lambda: db.query_one(
        "SELECT COUNT(*) AS c FROM memory_states WHERE last_review >= ?",
        (today_start,))["c"], 0)
    review_target = min(15, due_count + int(reviewed_today))
    if review_target > 0:
        blocks.append({
            "key": "review", "icon": "📅", "title": "间隔复习",
            "detail": f"{due_count} 道到期" if due_count else "今日到期已清空",
            "target": review_target, "done": min(int(reviewed_today), review_target),
            "page": "review",
        })

    # 2) 错题重练：错题中已到复习期的优先（IN 列表截断到 500，防参数超限）
    mistake_ids: list[int] = safe_call(
        lambda: __import__("apex_mistakes").mistake_question_ids(db), [])[:500]
    due_mistakes = 0
    if mistake_ids:
        placeholders = ",".join("?" * len(mistake_ids))
        now_iso = _dt.datetime.now().isoformat(timespec="seconds")
        due_mistakes = safe_call(lambda: db.query_one(
            f"SELECT COUNT(*) AS c FROM memory_states WHERE question_id IN ({placeholders}) "
            "AND next_review IS NOT NULL AND next_review <= ?",
            (*mistake_ids, now_iso))["c"], 0)
    if mistake_ids:
        target = min(5, max(int(due_mistakes), min(3, len(mistake_ids))))
        done = len([q for q in done_qids if q in set(mistake_ids)])
        blocks.append({
            "key": "mistakes", "icon": "🩹", "title": "错题重练",
            "detail": (f"{due_mistakes} 道错题已到重练期" if due_mistakes
                       else f"错题本共 {len(mistake_ids)} 道"),
            "target": target, "done": min(done, target),
            "page": "practice", "mode": "weak",
        })

    # 3) 薄弱专项：优先级最高的薄弱模块
    analytics = learning_analytics(db)
    weakest = analytics.get("weakest")
    if weakest:
        done_weak = len([r for r in todays if r.get("category") == weakest])
        blocks.append({
            "key": "weak", "icon": "🎯", "title": f"薄弱专项 · {weakest}",
            "detail": "正确率最低的模块，优先补强",
            "target": 8, "done": min(done_weak, 8),
            "page": "practice", "mode": "special", "category": weakest,
        })

    # 4) 新题保量
    new_target = 5
    blocks.append({
        "key": "new", "icon": "🆕", "title": "新题拓展",
        "detail": "接触没做过的题，保持进度",
        "target": new_target, "done": min(done_total, new_target),
        "page": "practice", "mode": "new",
    })

    total_target = sum(b["target"] for b in blocks)
    total_done = sum(b["done"] for b in blocks)
    return {
        "date": _dt.date.today().isoformat(),
        "blocks": blocks,
        "total_target": total_target,
        "total_done": total_done,
        "all_done": total_target > 0 and total_done >= total_target,
    }


def learning_analytics(db: Database, xp_goal: int = 100, user_id: int | None = None) -> dict[str, Any]:
    """仪表盘聚合数据。

    user_id 为多用户预留参数：当前 schema（user_knowledge_states/user_ability）
    是单用户口径、无 user_id 列，参数暂不参与查询；将来加列后在此处接 WHERE 过滤。
    """
    _ = user_id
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

    from .prereq import gaokao_weight

    modules = []
    for cat in set(weights) | set(stat):
        total, correct = stat.get(cat, (0, 0))
        if total == 0:
            continue  # 零尝试知识点没有正确率证据，不参与"薄弱模块"优先级排名
        accuracy = correct / total
        # 权重三级：标签表 importance（名字全等）→ 高考分值权重（分类名归一，
        # 治"立体几何与空间向量模块"这类不规范名全部回退 0.5 的老毛病）→ 0.5
        weight = weights.get(cat)
        if weight is None:
            weight = gaokao_weight(cat) or 0.5
        gap = 1.0 - accuracy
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

    # 只统计近 90 天：陈年老错题早已订正，不该永远霸榜
    top_rows = safe_call(
        lambda: db.query_all(
            "SELECT q.id AS id, q.content AS content, COUNT(*) AS wrong "
            "FROM attempts a JOIN questions q ON a.question_id = q.id "
            "WHERE a.is_correct = 0 AND a.created_at >= datetime('now', '-90 days') "
            "GROUP BY q.id ORDER BY wrong DESC LIMIT 5"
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
