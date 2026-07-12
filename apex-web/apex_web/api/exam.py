"""考卷 API：真题档案 + 新高考结构模拟卷 + 整卷批改。

  * GET  /exam/papers            真题档案列表（含个人最近成绩）
  * POST /exam/papers            管理员从题库组卷
  * POST /exam/papers/import     管理员 JSON 导入整卷（真题录入的主通道）
  * POST /exam/papers/sample     管理员一键生成示例卷（含选择题样题，幂等）
  * DELETE /exam/papers/{pid}    管理员删卷
  * POST /exam/papers/{pid}/start  开做档案卷
  * POST /exam/generate          智能组模拟卷（新高考 19 题结构）
  * POST /exam/submit            交卷批改（多选题按高考规则部分得分）
  * GET  /exam/history           个人考试历史
"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .auth import require_admin
from .context import get_db, get_main_db

router = APIRouter(prefix="/exam", tags=["exam"])


class ExamSubmitRequest(BaseModel):
    exam_id: str
    answers: dict[str, str]   # {"qid": "answer_text"}
    time_used: int             # seconds


class PaperItemSpec(BaseModel):
    question_id: int
    section: str = ""
    score: float = 5


class PaperCreateRequest(BaseModel):
    title: str
    year: int = 0
    region: str = ""
    paper_type: str = "真题"
    duration_minutes: int = 120
    note: str = ""
    questions: list[PaperItemSpec] = Field(default_factory=list)


class PaperImportRequest(BaseModel):
    title: str
    year: int = 0
    region: str = ""
    paper_type: str = "真题"
    duration_minutes: int = 120
    note: str = ""
    questions: list[dict[str, Any]] = Field(default_factory=list)


def _config_key(exam_id: str) -> str:
    return f"exam:{exam_id}"


def _clip_content(text: str, limit: int = 80) -> str:
    """截断题干但不把 $...$ 公式拦腰砍断（残留未配对的 $ 会导致前端无法渲染）。"""
    clipped = (text or "")[:limit]
    if clipped.count("$") % 2 == 1:
        clipped = clipped[: clipped.rfind("$")]
    return clipped


def _open_session(built: dict[str, Any], *, paper: dict[str, Any] | None = None) -> dict[str, Any]:
    """把组好的卷子持久化为个人考试会话，返回给前端的开考 payload。"""
    from apex_db.crud.reviews import set_config

    db = get_db()
    exam_id = str(int(time.time() * 1000))
    set_config(db, _config_key(exam_id), json.dumps({
        "questions": built["graded_questions"],
        "total_score": built["total_score"],
        "paper": paper,
        "created_at": time.time(),
    }, ensure_ascii=False))
    return {
        "exam_id": exam_id,
        "paper": paper,
        "total_score": built["total_score"],
        "duration_minutes": built["duration_minutes"],
        "sections": built["sections"],
    }


# ── 真题档案 ─────────────────────────────────────────────────────


@router.get("/papers")
async def get_papers() -> dict[str, Any]:
    from apex_web.core.exam_papers import get_exam_history, list_papers

    db = get_db()
    papers = list_papers(db)
    # 个人最近成绩按 paper_id 归并（最新一次 + 最好一次）
    history = get_exam_history(db, limit=50)
    latest: dict[int, dict[str, Any]] = {}
    best: dict[int, float] = {}
    for h in history:
        pid = h.get("paper_id")
        if pid is None:
            continue
        if pid not in latest:
            latest[pid] = h
        best[pid] = max(best.get(pid, 0.0), float(h.get("percentage") or 0))
    for p in papers:
        h = latest.get(p["id"])
        p["last_result"] = (
            {"percentage": h.get("percentage"), "total_earned": h.get("total_earned"),
             "total_possible": h.get("total_possible"), "ts": h.get("ts")}
            if h else None
        )
        p["best_percentage"] = best.get(p["id"])
    return {"papers": papers}


@router.post("/papers")
async def create_paper_api(req: PaperCreateRequest) -> dict[str, Any]:
    require_admin()
    from apex_web.core.exam_papers import create_paper

    try:
        pid = create_paper(
            get_main_db(), title=req.title, year=req.year, region=req.region,
            paper_type=req.paper_type, duration_minutes=req.duration_minutes,
            note=req.note, items=[i.model_dump() for i in req.questions],
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True, "paper_id": pid}


@router.post("/papers/import")
async def import_paper_api(req: PaperImportRequest) -> dict[str, Any]:
    require_admin()
    from apex_web.core.exam_papers import import_paper

    try:
        result = import_paper(
            get_main_db(), title=req.title, year=req.year, region=req.region,
            paper_type=req.paper_type, duration_minutes=req.duration_minutes,
            note=req.note, questions=req.questions,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"ok": True, **result}


@router.post("/papers/sample")
async def create_sample_paper() -> dict[str, Any]:
    """一键生成「示例样卷」：补种选择题样题并按新高考结构组一张演示卷（幂等）。"""
    require_admin()
    from apex_web.core.sample_paper import ensure_sample_paper

    return ensure_sample_paper(get_main_db())


@router.delete("/papers/{pid}")
async def delete_paper_api(pid: int, delete_questions: bool = False) -> dict[str, Any]:
    require_admin()
    from apex_web.core.exam_papers import delete_paper

    if not delete_paper(get_main_db(), pid, delete_questions=delete_questions):
        raise HTTPException(404, "试卷不存在")
    return {"ok": True}


@router.post("/papers/{pid}/start")
async def start_paper(pid: int) -> dict[str, Any]:
    from apex_web.core.exam_papers import build_paper_exam

    built = build_paper_exam(get_db(), pid)
    if built is None:
        raise HTTPException(404, "试卷不存在或没有题目")
    return _open_session(built, paper=built["paper"])


# ── 智能组卷（模拟）──────────────────────────────────────────────


@router.post("/generate")
async def generate_exam() -> dict[str, Any]:
    from apex_web.core.exam_papers import build_sim_exam

    built = build_sim_exam(get_db())
    if not built["graded_questions"]:
        raise HTTPException(409, "题库为空，无法组卷")
    return _open_session(built, paper=None)


# ── 交卷批改 ─────────────────────────────────────────────────────


def _earned_score(fb: dict[str, Any], score_each: float) -> float:
    """单题得分：多选漏选按高考规则给一半分（全对满分、漏选部分分、错选 0 分）。"""
    if fb.get("correct") is True:
        return score_each
    if fb.get("partial"):
        return round(score_each / 2, 1)
    return 0.0


@router.post("/submit")
async def submit_exam(req: ExamSubmitRequest) -> dict[str, Any]:
    from apex_db.crud import questions as questions_crud
    from apex_db.crud.reviews import get_config
    from apex_web.core.exam_papers import record_exam_history
    from apex_web.core.practice import check_answer, record_attempt

    db = get_db()
    raw = get_config(db, _config_key(req.exam_id))
    if not raw:
        raise HTTPException(status_code=404, detail="试卷已过期或不存在，请重新生成。")
    paper = json.loads(raw)

    results = []
    total_earned = 0.0
    total_possible = 0.0
    section_stat: dict[str, dict[str, float]] = {}

    # 按试卷原始题目全集批改（而非只看学生提交了答案的题），未作答的题按 0 分计入分母
    for item in paper["questions"]:
        qid = int(item["id"])
        score_each = float(item["score"])
        section = item.get("section") or "试题"
        total_possible += score_each
        stat = section_stat.setdefault(section, {"earned": 0.0, "possible": 0.0, "wrong": 0})
        stat["possible"] += score_each

        user_ans = (req.answers.get(str(qid)) or "").strip()
        row = questions_crud.get(db, qid)
        content = _clip_content(row.content if row else "")

        if not user_ans:
            stat["wrong"] += 1
            results.append({
                "qid": qid, "content": content, "correct": False,
                "user_answer": "", "standard_answer": item.get("answer", ""),
                "earned": 0, "max": score_each, "verdict": "未作答",
                "section": section, "question_type": item.get("question_type", "fill"),
            })
            continue

        fb = check_answer(db, qid, user_ans, enrich_with_ai=False)
        is_correct = bool(fb.get("correct"))
        earned = _earned_score(fb, score_each)
        total_earned += earned
        stat["earned"] += earned
        if not is_correct:
            stat["wrong"] += 1

        record_attempt(db, qid, is_correct=is_correct, user_answer=user_ans,
                        mistake_type=None if is_correct else fb.get("error_type"))

        results.append({
            "qid": qid, "content": content, "correct": is_correct,
            "user_answer": user_ans, "standard_answer": fb.get("standard_answer", item.get("answer", "")),
            "earned": earned, "max": score_each, "verdict": fb.get("verdict", ""),
            "section": section, "question_type": item.get("question_type", "fill"),
        })

    # 批改完成，清理试卷临时数据，避免 system_config 无限堆积
    try:
        db.execute("DELETE FROM system_config WHERE key = ?", (_config_key(req.exam_id),))
    except Exception:
        pass

    pct = round(total_earned / total_possible * 100, 1) if total_possible else 0
    weak_sections = [
        {"section": s, "wrong_count": int(v["wrong"]),
         "earned": round(v["earned"], 1), "possible": round(v["possible"], 1)}
        for s, v in section_stat.items()
    ]

    paper_meta = paper.get("paper") or None
    import datetime as _dt
    record_exam_history(db, {
        "exam_id": req.exam_id,
        "paper_id": (paper_meta or {}).get("id"),
        "paper_title": (paper_meta or {}).get("title") or "智能模拟卷",
        "ts": _dt.datetime.now().isoformat(timespec="seconds"),
        "time_used": req.time_used,
        "total_earned": round(total_earned, 1),
        "total_possible": round(total_possible, 1),
        "percentage": pct,
        "sections": weak_sections,
    })

    return {
        "exam_id": req.exam_id,
        "paper": paper_meta,
        "time_used": req.time_used,
        "total_earned": round(total_earned, 1),
        "total_possible": round(total_possible, 1),
        "percentage": pct,
        "grade": "优秀" if pct >= 90 else "良好" if pct >= 75 else "中等" if pct >= 60 else "需加油",
        "results": results,
        "weak_sections": weak_sections,
    }


@router.get("/history")
async def exam_history(limit: int = 20) -> dict[str, Any]:
    from apex_web.core.exam_papers import get_exam_history

    return {"history": get_exam_history(get_db(), limit=max(1, min(50, limit)))}
