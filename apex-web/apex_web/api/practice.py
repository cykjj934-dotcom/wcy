"""Practice API：练题、判定、提示、变式、收藏。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from .context import get_db
from .models import AnswerFeedback, AnswerRequest

router = APIRouter(prefix="/practice", tags=["practice"])
search_router = APIRouter(tags=["search"])


@router.get("/question")
def get_question(
    mode: str = "random", category: str | None = None, qid: int | None = None,
) -> dict[str, Any]:
    db = get_db()
    from apex_web.core.practice import practice_data
    return practice_data(db, mode, category=category, qid=qid)


@router.post("/answer")
def submit_answer(req: AnswerRequest) -> AnswerFeedback:
    from apex_db.crud import questions as q_crud
    from apex_web.core import question_graph
    from apex_web.core import geometry_graph

    db = get_db()
    from apex_web.core.practice import check_answer, record_attempt
    import traceback as _tb

    try:
        fb = check_answer(db, req.qid, req.answer)
        xp = 0
        graph_img = None
        if fb["correct"] is not None:
            raw = record_attempt(
                db, req.qid,
                is_correct=bool(fb["correct"]),
                mistake_type=None if fb["correct"] else fb.get("error_type"),
                user_answer=req.answer,
            )
            xp_val = raw.get("xp", 0)
            # v5.3: 安全处理多种返回类型 (int, XPResult, None)
            if hasattr(xp_val, 'xp') and xp_val.xp is not None:
                xp = int(xp_val.xp)
            elif isinstance(xp_val, (int, float)):
                xp = int(xp_val)
            else:
                xp = 0

            # 获取题目文本（优先函数图，兜底几何图）
            q_text = ""
            try:
                q = q_crud.get(db, req.qid)
                q_text = q.content if q else ""
            except Exception:
                pass

            # 函数图像（仅当题目包含"如图"时生成）
            if '如图' in q_text:
                g = question_graph.generate_answer_graph(q_text, fb.get("standard_answer", ""))
                if g and g.get("success"):
                    graph_img = g["image"]

            if not graph_img and '如图' in q_text:
                geo = geometry_graph.generate_geometry_answer_graph(q_text)
                if geo and geo.get("success"):
                    graph_img = geo["image"]

        return AnswerFeedback(**fb, xp=xp, graph_image=graph_img)
    except Exception as e:
        from apex_logger import get_logger
        get_logger("apex.web").error("submit_answer failed: %s\n%s", e, _tb.format_exc())
        raise


@router.get("/hint/{qid}")
def get_hint(qid: int) -> list[dict[str, Any]]:
    db = get_db()
    from apex_web.core.practice import hint_ladder
    return hint_ladder(db, qid)


@router.get("/variant/{qid}")
def get_variant(qid: int) -> list[dict[str, Any]]:
    db = get_db()
    from apex_web.core.practice import generate_variant
    return generate_variant(db, qid)


@router.post("/premium/{qid}")
def mark_premium(qid: int) -> dict[str, bool]:
    db = get_db()
    from apex_web.core.practice import mark_premium_question
    return {"ok": mark_premium_question(db, qid)}


# ── 搜索端点（位于 /api/search）─────────────────────────────────

@search_router.get("/search")
def search_questions(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """联合搜索 questions 和 knowledge_tags，支持中英文关键词。"""
    db = get_db()
    query_pattern = f"%{q}%"

    results = {
        "query": q,
        "questions": [],
        "tags": [],
        "total": 0,
    }

    try:
        # 搜索题目
        q_rows = db.query_all(
            "SELECT id, content, answer, category, sub_category, difficulty, tags "
            "FROM questions "
            "WHERE content LIKE ? OR answer LIKE ? OR category LIKE ? OR sub_category LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (query_pattern, query_pattern, query_pattern, query_pattern, limit),
        )
        for row in q_rows:
            results["questions"].append({
                "type": "question",
                "id": row["id"],
                "content": (row["content"] or "")[:100],
                "category": row.get("category", ""),
                "sub_category": row.get("sub_category", ""),
                "difficulty": row.get("difficulty"),
                "tags": row.get("tags", ""),
            })
    except Exception as e:
        from apex_logger import get_logger
        get_logger(__name__).warning("搜索 questions 失败: %s", e)

    try:
        # 搜索知识点标签
        t_rows = db.query_all(
            "SELECT id, name, category, importance "
            "FROM knowledge_tags "
            "WHERE name LIKE ? OR category LIKE ? "
            "ORDER BY id LIMIT ?",
            (query_pattern, query_pattern, limit),
        )
        for row in t_rows:
            results["tags"].append({
                "type": "tag",
                "id": row["id"],
                "name": row["name"],
                "category": row.get("category", ""),
                "importance": row.get("importance"),
            })
    except Exception as e:
        from apex_logger import get_logger
        get_logger(__name__).warning("搜索 knowledge_tags 失败: %s", e)

    results["total"] = len(results["questions"]) + len(results["tags"])
    return results
