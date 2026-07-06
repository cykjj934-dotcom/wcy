"""错题本核心逻辑（从 apex-ui Streamlit 解耦）。"""

from __future__ import annotations

from typing import Any

from apex_db import Database

from .util import safe_call


def mistakes_data(db: Database) -> dict[str, Any]:
    import apex_mistakes as m

    qids = safe_call(lambda: m.mistake_question_ids(db), [])
    by_type = safe_call(lambda: m.error_type_distribution(db), {})
    weak = safe_call(lambda: m.weak_points(db), [])

    return {
        "count": len(qids),
        "by_error_type": [{"type": k, "count": v} for k, v in (by_type or {}).items()],
        "weak_points": [{"name": k, "weight": v} for k, v in (weak or {}).items()],
    }


def priority_mistakes(db: Database, data: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    import apex_mistakes as m
    from apex_db.crud import questions as questions_crud

    qids = safe_call(lambda: m.mistake_question_ids(db), [])
    out = []
    for qid in qids[:30]:
        q = safe_call(lambda qid=qid: questions_crud.get(db, qid), None)
        if q is None:
            continue
        wrong = safe_call(lambda qid=qid: m.wrong_count(db, qid), 1)
        diff = float(q.difficulty or 0.5)
        out.append({
            "id": q.id,
            "content": q.content,
            "category": q.category,
            "difficulty_stars": "★" * max(1, min(5, round(diff * 5))),
            "wrong_count": wrong,
            "priority": int(wrong * diff * 100),
        })
    out.sort(key=lambda x: x["priority"], reverse=True)
    return out


def root_cause(db: Database, qid: int) -> list[dict[str, Any]]:
    import apex_mistakes as m

    return safe_call(lambda: m.root_cause(db, qid), [])
