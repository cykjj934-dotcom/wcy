"""Dashboard API：今天学什么。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_config, get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/")
def get_dashboard() -> dict[str, Any]:
    from apex_db.crud import memory as memory_crud
    import apex_mistakes as m

    from apex_web.core.dashboard import learning_analytics

    db = get_db()
    cfg = get_config()
    xp_goal = max(1, int(getattr(cfg, "daily_xp_goal", 100)))
    data = learning_analytics(db, xp_goal=xp_goal)
    data["xp_goal"] = xp_goal
    data["due_count"] = memory_crud.count_due(db)
    data["mistakes_count"] = len(m.mistake_question_ids(db))
    return data
