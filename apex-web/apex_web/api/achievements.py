"""FastAPI router for the Achievements (成就系统) system."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter
from pydantic import BaseModel

from apex_achievements import AchievementTracker
from apex_achievements.definitions import get_definition
from .context import get_db

router = APIRouter(prefix="/achievements", tags=["achievements"])


@router.get("/")
def get_achievements() -> dict[str, Any]:
    db = get_db()
    try:
        tracker = AchievementTracker(db)
        # Ensure achievements are seeded in the DB
        tracker.seed()
        
        # Build metrics context for achievement evaluation
        ctx = tracker.build_context()
        
        # Check and unlock achievements on load
        newly_unlocked = tracker.check_and_unlock(ctx)
        
        # Fetch current progress for all achievements
        progress_items = tracker.progress(ctx)
        
        # Format the list of achievements
        achievements_list = []
        for p in progress_items:
            defn = get_definition(p.key)
            desc = defn.description if defn else ""
            xp = defn.xp_reward if defn else 0
            
            achievements_list.append({
                "key": p.key,
                "name": p.name,
                "description": desc,
                "icon": p.icon,
                "rarity": p.rarity.value,
                "category": p.category,
                "unlocked": p.unlocked,
                "current": int(p.current) if p.current.is_integer() else round(p.current, 1),
                "threshold": int(p.threshold) if p.threshold.is_integer() else round(p.threshold, 1),
                "progress_pct": min(100, round(p.progress * 100)),
                "xp_reward": xp,
            })
            
        recent = tracker.recent_unlocked(limit=5)
        recent_list = [
            {
                "name": r.name,
                "icon": r.icon,
                "unlocked_at": r.unlocked_at,
                "rarity": r.rarity,
            }
            for r in recent
        ]

        return {
            "success": True,
            "achievements": achievements_list,
            "recent": recent_list,
            "unlocked_count": tracker.unlocked_count(),
            "total_count": len(progress_items),
            "new_unlocks": [
                {"name": n.name, "rarity": n.rarity.value, "xp": n.xp_reward}
                for n in newly_unlocked
            ],
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
