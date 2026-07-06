"""Mistakes API：错题本与好题典藏。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_db

router = APIRouter(prefix="/mistakes", tags=["mistakes"])


@router.get("/")
def list_mistakes() -> dict[str, Any]:
    from apex_db.crud import questions as questions_crud
    from apex_web.core.mistakes import mistakes_data, priority_mistakes
    import apex_mistakes as m

    db = get_db()
    data = mistakes_data(db)
    qids = m.mistake_question_ids(db)[:50]
    items = []
    for qid in qids:
        q = questions_crud.get(db, qid)
        if q is None:
            continue
        items.append({
            "id": q.id,
            "content": q.content,
            "category": q.category,
            "difficulty_stars": "★" * max(1, min(5, round((q.difficulty or 0.5) * 5))),
        })

    return {
        "count": data["count"],
        "by_error_type": data["by_error_type"],
        "weak_points": data["weak_points"],
        "items": items,
        "priority": priority_mistakes(db, data)[:10],
    }


@router.get("/root-cause/{qid}")
def get_root_cause(qid: int) -> list[dict[str, Any]]:
    db = get_db()
    from apex_web.core.mistakes import root_cause
    return root_cause(db, qid)
