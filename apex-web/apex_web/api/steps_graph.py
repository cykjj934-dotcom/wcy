"""Step-by-step API：分步解析。

知识图谱相关端点见 api/knowledge_graph.py（两者此前共享一个文件纯属命名巧合）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_db

router = APIRouter(tags=["steps"])


@router.get("/step-by-step/{qid}")
async def get_step_by_step(qid: int, force: bool = False) -> dict[str, Any]:
    """获取分步解析（标注每一步定理/公理依据）。"""
    from apex_web.core.step_by_step import generate_step_by_step
    steps = generate_step_by_step(get_db(), qid, force_regenerate=force)
    return {"question_id": qid, "steps": steps, "count": len(steps)}
