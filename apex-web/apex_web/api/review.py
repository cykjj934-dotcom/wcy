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

    import datetime as _dt

    db = get_db()
    plan = review_plan_data(db)
    out = []
    for qid in plan["queue"][: min(plan["due_count"], limit)]:
        q = questions_crud.get(db, qid)
        if q is None:
            continue
        item = {
            "id": q.id,
            "content": q.content,
            "category": q.category,
            "difficulty_stars": "★" * max(1, min(5, round((q.difficulty or 0.5) * 5))),
            "repetitions": 0,
            "last_review_days_ago": None,
            "overdue_days": None,
            "_parent": getattr(q, "parent_id", None),
        }
        # 间隔透明化：告诉学生这道题为什么今天出现（上次复习时间 / 已复习次数 / 逾期天数）
        try:
            ms = db.query_one(
                "SELECT repetitions, last_review, next_review FROM memory_states WHERE question_id=?",
                (qid,),
            )
            if ms:
                item["repetitions"] = int(ms.get("repetitions") or 0)
                now = _dt.datetime.now()
                if ms.get("last_review"):
                    last = _dt.datetime.fromisoformat(ms["last_review"])
                    item["last_review_days_ago"] = max(0, (now - last).days)
                if ms.get("next_review"):
                    due = _dt.datetime.fromisoformat(ms["next_review"])
                    item["overdue_days"] = max(0, (now - due).days)
        except Exception:  # noqa: BLE001
            pass
        out.append(item)
    from apex_web.core.practice import attach_figure_fields
    attach_figure_fields(db, out, parent_key="_parent")
    for it in out:
        it.pop("_parent", None)
    return out


@router.get("/{qid}/answer")
def get_answer(qid: int):
    """获取题目答案（用户手动点击"显示答案"后请求）。"""
    from apex_db.crud import questions as questions_crud
    db = get_db()
    q = questions_crud.get(db, qid)
    if q is None:
        return {"error": "题目不存在"}
    result = {"id": q.id, "answer": q.answer}
    if hasattr(q, "solution"):
        result["solution"] = q.solution
    return result


@router.post("/{qid}/rating")
def submit_rating(
    qid: int,
    rating: int = Query(..., ge=1, le=5, description="1=again, 2=hard, 3=familiar, 4=good, 5=easy"),
) -> dict[str, Any]:
    db = get_db()
    from apex_web.core.review import grade_review

    rating_map = {1: "again", 2: "hard", 3: "familiar", 4: "good", 5: "easy"}
    return grade_review(db, qid, rating_map.get(rating, "good"))
