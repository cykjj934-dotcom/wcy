"""Review API：FSRS 复习调度。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from .context import get_db

router = APIRouter(prefix="/review", tags=["review"])


@router.get("/")
def list_due(
    limit: int = Query(50, ge=1, le=500, description="最大返回数量"),
) -> list[dict[str, Any]]:
    from apex_db.crud import questions as questions_crud
    from apex_web.core.review import review_plan_data

    db = get_db()
    plan = review_plan_data(db)
    out = []
    for qid in plan["queue"][: min(plan["due_count"], limit)]:
        q = questions_crud.get(db, qid)
        if q is None:
            continue
        out.append({
            "id": q.id,
            "content": q.content,
            "category": q.category,
            "difficulty_stars": "★" * max(1, min(5, round((q.difficulty or 0.5) * 5))),
        })
    return out


@router.post("/{qid}/rating")
def submit_rating(
    qid: int,
    rating: int = Query(..., ge=1, le=4, description="1=again, 2=hard, 3=good, 4=easy"),
) -> dict[str, Any]:
    db = get_db()
    from apex_web.core.review import grade_review

    rating_map = {1: "again", 2: "hard", 3: "good", 4: "easy"}
    return grade_review(db, qid, rating_map.get(rating, "good"))
