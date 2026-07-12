"""复习核心逻辑（从 apex-ui Streamlit 解耦）。"""

from __future__ import annotations

from typing import Any

from apex_db import Database

from .util import safe_call

_RATING_KEYS = {"again", "hard", "familiar", "good", "easy"}


def review_plan_data(db: Database) -> dict[str, Any]:
    from apex_review_scheduler import get_daily_plan

    plan = safe_call(lambda: get_daily_plan(db), None)
    if plan is None:
        return {"due_count": 0, "new_count": 0, "total": 0, "est_minutes": 0, "queue": []}
    return {
        "due_count": int(getattr(plan, "due_count", 0)),
        "new_count": int(getattr(plan, "new_count", 0)),
        "total": int(getattr(plan, "total_count", 0)),
        "est_minutes": int(getattr(plan, "est_minutes", 0)),
        "queue": list(getattr(plan, "ordered_ids", [])),
    }


def grade_review(db: Database, qid: int, rating: str) -> dict[str, Any]:
    name = str(rating).strip().lower()
    if name not in _RATING_KEYS:
        return {"scheduled": False, "interval_days": 0.0, "rating": name}

    def _do() -> dict[str, Any]:
        from apex_fsrs import Rating, ReviewScheduler
        rmap = {"again": Rating.AGAIN, "hard": Rating.HARD,
                "familiar": Rating.FAMILIAR,
                "good": Rating.GOOD, "easy": Rating.EASY}
        result = ReviewScheduler(db).schedule_review(qid, rmap[name])
        if name == "again":
            safe_call(
                lambda: __import__("apex_mistakes").record_practice_result(
                    db, qid, is_correct=False),
                None)
        return {"scheduled": True, "interval_days": float(result.interval_days), "rating": name}

    return safe_call(_do, {"scheduled": False, "interval_days": 0.0, "rating": name})
