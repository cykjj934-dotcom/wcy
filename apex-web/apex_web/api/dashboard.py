"""Dashboard API：今天学什么。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_config, get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/")
async def get_dashboard() -> dict[str, Any]:
    from apex_db.crud import memory as memory_crud
    import apex_mistakes as m

    from apex_web.core.dashboard import gaokao_countdown, learning_analytics

    db = get_db()
    cfg = get_config()
    # XP 目标是个人偏好：用户设置优先，缺省回退全局配置
    from ..core import user_settings
    xp_goal = max(1, int(user_settings.effective(
        db, "daily_xp_goal", cfg, "daily_xp_goal", 100)))
    data = learning_analytics(db, xp_goal=xp_goal)
    data["xp_goal"] = xp_goal
    data["due_count"] = memory_crud.count_due(db)
    data["mistakes_count"] = len(m.mistake_question_ids(db))

    # 高考倒计时：中国学生的第一心理锚点
    from .context import get_current_user
    user = get_current_user() or {}
    data["gaokao"] = gaokao_countdown(db, user.get("grade"))

    # 本周进步统计
    import datetime as _dt
    today = _dt.date.today()
    week_start = today - _dt.timedelta(days=today.weekday())  # 周一

    # 本周正确率
    week_attempts = db.query_all(
        "SELECT is_correct FROM attempts WHERE created_at >= ?",
        (week_start.isoformat(),)
    )
    if week_attempts:
        week_total = len(week_attempts)
        week_correct = sum(a["is_correct"] for a in week_attempts)
        week_accuracy = round(week_correct / week_total * 100, 1)
    else:
        week_accuracy = 0
        week_total = 0

    # 上周正确率
    prev_week_start = week_start - _dt.timedelta(days=7)
    prev_week_end = week_start
    prev_attempts = db.query_all(
        "SELECT is_correct FROM attempts WHERE created_at >= ? AND created_at < ?",
        (prev_week_start.isoformat(), prev_week_end.isoformat())
    )
    if prev_attempts:
        prev_total = len(prev_attempts)
        prev_correct = sum(a["is_correct"] for a in prev_attempts)
        prev_accuracy = round(prev_correct / prev_total * 100, 1)
    else:
        prev_accuracy = 0

    data["week_progress"] = {
        "accuracy": week_accuracy,
        "prev_accuracy": prev_accuracy,
        "improvement": round(week_accuracy - prev_accuracy, 1),
        "total": week_total,
    }

    return data


@router.get("/today-plan")
async def get_today_plan() -> dict[str, Any]:
    """结构化今日学习计划：到期复习 → 错题重练 → 薄弱专项 → 新题保量。"""
    from apex_web.core.dashboard import today_plan

    return today_plan(get_db())


@router.post("/goal")
async def set_learning_goal(goal: dict[str, Any]):
    """设置自定义当日知识点选题目标。"""
    import json as _json
    from apex_db.crud.reviews import set_config

    db = get_db()
    topic = goal.get("topic", "")
    count = goal.get("count", 5)
    set_config(db, "daily_learning_goal", _json.dumps({"topic": topic, "count": count}))
    return {"ok": True}


@router.get("/goal")
async def get_learning_goal():
    """获取自定义当日知识点选题目标。"""
    import json as _json
    from apex_db.crud.reviews import get_config as get_cfg

    db = get_db()
    raw = get_cfg(db, "daily_learning_goal", "")
    return _json.loads(raw) if raw else {"topic": "", "count": 5}
