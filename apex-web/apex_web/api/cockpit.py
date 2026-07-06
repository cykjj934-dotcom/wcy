"""Cockpit API：AI 训练舱。

路由由 core.cockpit.AIRouter 负责：
  * 难度 ≤3 → 本地 deepseek-r1:7b（推理强，免费离线）
  * 难度 ≥4 → 本地 deepseek-r1:7b 或 DeepSeek API（按 prefer_local 与可用性）
  * 数学最终答案 → SymPy 精确裁决
  * 全不可用 → 明确提示，不崩、不空白
"""

from __future__ import annotations

from fastapi import APIRouter

from ..core.cockpit import get_airouter
from .models import CockpitRequest, CockpitResponse

router = APIRouter(prefix="/cockpit", tags=["cockpit"])


def _get_router():
    """使用全局 AIRouter 单例，确保缓存和监控数据跨请求持久化。"""
    return get_airouter()


@router.post("/")
def cockpit(req: CockpitRequest) -> CockpitResponse:
    """AI 训练舱主入口。

    - message 为空 → 出题
    - message 非空 + 历史里有题 → 判题
    - message 非空 + 无题 → 自由问答
    """
    router_inst = _get_router()

    # 出题模式
    if not req.message or not req.message.strip():
        try:
            result = router_inst.generate_problem(req.topic, req.difficulty)
            decision = result.get("decision")
            model_info = f"{decision.provider.upper()}: {decision.model}" if decision else None
            return CockpitResponse(
                question=result["question"],
                reply=result["question"],
                reasoning=result.get("reasoning"),
                finished=False,
                model_source=model_info,
            )
        except RuntimeError as e:
            return CockpitResponse(reply=f"⚠️ {e}", finished=False)

    # 取历史里第一条 assistant 消息作为"当前题"
    question_text = ""
    try:
        if req.history and req.history[0].role == "assistant":
            question_text = req.history[0].content
    except Exception:  # noqa: BLE001
        question_text = ""

    try:
        if question_text:
            result = router_inst.judge_answer(
                req.topic, req.difficulty, question_text, req.message,
            )
            decision = result.get("decision")
            model_info = f"{decision.provider.upper()}: {decision.model}" if decision else None
            return CockpitResponse(
                reply=result["reply"],
                reasoning=result.get("reasoning"),
                is_correct=result.get("is_correct"),
                error_type=result.get("error_type"),
                finished=bool(result.get("finished")),
                model_source=model_info,
            )
        result = router_inst.free_chat(req.difficulty, req.message)
        decision = result.get("decision")
        model_info = f"{decision.provider.upper()}: {decision.model}" if decision else None
        return CockpitResponse(
            reply=result["reply"],
            reasoning=result.get("reasoning"),
            finished=False,
            model_source=model_info,
        )
    except RuntimeError as e:
        return CockpitResponse(reply=f"⚠️ {e}", finished=False)
