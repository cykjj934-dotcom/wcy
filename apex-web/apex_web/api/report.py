"""学习报告 API：周/月复盘，接入 apex-review-engine（薄弱点推送、避坑手册、方法论沉淀）。"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Query

from .context import get_db

router = APIRouter(prefix="/report", tags=["report"])


def _serialize(result: Any) -> dict[str, Any]:
    data = result.to_dict()
    if result.handbook:
        data["top_errors"] = [e.to_dict() for e in result.handbook.top_errors]
        data["handbook_source"] = result.handbook.source
    return data


@router.get("/weekly")
async def get_weekly_report() -> dict[str, Any]:
    """本周复盘：概览、薄弱点推送、高频错误、下周建议。

    纯统计模板生成（确定性、瞬时）——复盘是数据汇总，不需要模型。"""
    from apex_review_engine.weekly import generate_weekly_review

    db = get_db()
    result = await asyncio.to_thread(generate_weekly_review, db)
    return _serialize(result)


@router.get("/monthly")
async def get_monthly_report(
    year: int = Query(default=0), month: int = Query(default=0),
) -> dict[str, Any]:
    """本月（或指定年月）复盘。纯统计模板生成。"""
    from apex_review_engine.monthly import generate_monthly_review

    db = get_db()
    today = date.today()
    y, m = year or today.year, month or today.month
    result = await asyncio.to_thread(generate_monthly_review, db, y, m)
    return _serialize(result)


@router.get("/gaokao-prediction")
def get_gaokao_prediction() -> dict[str, Any]:
    """高考分数预测（纯统计：难度分桶正确率 × 新高考卷面结构，整卷历史校准）。"""
    from apex_web.core.prediction import gaokao_prediction

    return gaokao_prediction(get_db())


@router.get("/trend")
def get_trend(days: int = Query(30, ge=7, le=90)) -> dict[str, Any]:
    """近 N 天每日 XP / 做题数，供前端画轻量趋势图（取代原先服务端渲染的静态 PNG）。"""
    db = get_db()
    daily: dict[str, dict[str, Any]] = {}
    try:
        rows = db.query_all(
            "SELECT date, xp_earned, questions_done FROM daily_records WHERE date >= date('now', ?)",
            (f"-{days} days",),
        )
        daily = {r["date"]: dict(r) for r in rows}
    except Exception:
        pass

    if not any(int(v.get("xp_earned", 0)) > 0 for v in daily.values()):
        try:
            rows = db.query_all(
                "SELECT DATE(created_at) AS day, COUNT(*) AS total, "
                "SUM(CASE WHEN is_correct THEN 1 ELSE 0 END) AS correct "
                "FROM attempts WHERE created_at >= datetime('now', ?) GROUP BY day",
                (f"-{days} days",),
            )
            for r in rows:
                daily[r["day"]] = {
                    "xp_earned": int(r["total"]) * 10,
                    "questions_done": int(r["total"]),
                    "correct": int(r["correct"] or 0),
                }
        except Exception:
            pass

    points = []
    for i in range(days - 1, -1, -1):
        d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        rec = daily.get(d, {})
        questions = int(rec.get("questions_done", 0))
        correct = rec.get("correct")
        points.append({
            "date": d[5:],
            "xp": int(rec.get("xp_earned", 0)),
            "questions": questions,
            "accuracy": round(correct / questions, 3) if correct is not None and questions else None,
        })
    return {"points": points}
