"""学习画像 API：智力 / 专注力 / 自律 三指标（纯统计，不调用 AI）。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_db

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/cognitive")
def get_cognitive_metrics() -> dict[str, Any]:
    """基于真实做题数据计算三项 0-100 指标；数据不足时对应项返回 score=null 与引导提示。"""
    from apex_web.core.metrics import cognitive_metrics
    return cognitive_metrics(get_db())
