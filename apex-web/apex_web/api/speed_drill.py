"""速练 API：基础/中等/压轴 三模式，15题去重，计时支持。"""
from __future__ import annotations
from typing import Any
from fastapi import APIRouter, Query
from .context import get_db

router = APIRouter(prefix="/speed-drill", tags=["speed-drill"])

LEVEL_DIFFICULTY = {
    "basic":  (1, 2),   # 难度 1-2 星
    "medium": (3, 3),   # 难度 3 星
    "hard":   (4, 5),   # 难度 4-5 星
}
LEVEL_NAMES = {"basic": "基础速练", "medium": "中等速练", "hard": "压轴速练"}


@router.get("/")
async def get_drill(
    level: str = Query("basic", pattern="^(basic|medium|hard)$"),
    exclude_recent: bool = True,
    count: int = Query(15, ge=5, le=30),
) -> dict[str, Any]:
    from apex_web.core.practice import pick_practice_questions

    db = get_db()
    diff_range = LEVEL_DIFFICULTY.get(level, (1, 5))

    # 最近 7 天做过的题 ID（去重用，按母题排重与 pick_practice_questions 的候选池层级一致）
    exclude_ids: set[int] = set()
    if exclude_recent:
        try:
            rows = db.query_all(
                "SELECT DISTINCT question_id FROM attempts "
                "WHERE created_at >= datetime('now','-7 days')",
                ()
            )
            exclude_ids = {r["question_id"] for r in rows}
        except Exception:
            pass

    picked = pick_practice_questions(db, count=count, diff_range=diff_range, exclude_ids=exclude_ids)
    # 作答前不下发标准答案，批改统一走 /practice/answer
    questions = [
        {k: v for k, v in q.items() if k not in ("answer", "mother_id")}
        for q in picked
    ]

    return {
        "level": level,
        "level_name": LEVEL_NAMES.get(level, level),
        "count": len(questions),
        "questions": questions,
    }
