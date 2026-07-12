"""Cockpit API：AI 训练舱。

路由由 core.cockpit.AIRouter 负责：
  * 出题 / 判题 / 对话 → 本地 Ollama 主力模型（qwen3:30b-a3b，可配置）
  * 主力不可用 → deepseek-r1:14b → gemma 逐级降级
  * 数学最终答案 → SymPy 精确裁决
  * 全不可用 → 明确提示，不崩、不空白
"""

from __future__ import annotations

import asyncio
import json as _json
import re
from typing import Any, AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.cockpit import _extract_json, get_airouter
from .models import ChatMessage, CockpitRequest, CockpitResponse

router = APIRouter(prefix="/cockpit", tags=["cockpit"])

# ── Think 标签正则（与 core.cockpit 保持一致）───────────────────────
_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


def _get_router():
    """使用全局 AIRouter 单例，确保缓存和监控数据跨请求持久化。"""
    return get_airouter()


@router.post("/")
async def cockpit(req: CockpitRequest) -> CockpitResponse:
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


# ── SSE 流式端点：自由问答打字机效果 ────────────────────────────────

class ChatStreamRequest(CockpitRequest):
    """流式端点请求体（与普通端点完全兼容）。"""
    pass


def _send_event(type_: str, payload: Any) -> str:
    """生成 SSE data 行。"""
    return f"data: {_json.dumps({'type': type_, 'payload': payload}, ensure_ascii=False)}\n\n"


def _split_think(text: str) -> tuple[str, str]:
    """把 <think>…</think> 拆成（思维链, 干净正文）。"""
    thinks = _THINK_RE.findall(text or "")
    reasoning = "\n".join(t.strip() for t in thinks).strip()
    clean = _THINK_RE.sub("", text or "").strip()
    return reasoning, clean


@router.post("/stream")
async def free_chat_stream(req: ChatStreamRequest) -> StreamingResponse:
    """自由问答 SSE 流式版本（打字机效果）。

    Event 格式（每条均以 "data: <json>\\n\\n" 推送）：
      - type="reasoning"  payload={"text": "..."}  —— 思维链（识别到 <think> 时立即发送）
      - type="token"      payload={"text": "..."}  —— 逐 token 正文
      - type="done"       payload={"reply": "...", "reasoning": "...", "finished": bool}
      - type="error"      payload={"message": "..."}

    适用场景：概念讲解、追问、自由对话等需要流式体验的交互。
    出题/判题场景继续使用同步 POST /cockpit/（结构化响应，无打字机需求）。
    """
    async def event_stream() -> AsyncIterator[str]:
        # 防注入检测（与 AIRouter 内部逻辑保持一致）
        if req.message and router_inst._looks_like_injection(req.message):  # noqa: SLF001
            yield _send_event("error", {"message": "我只回答数学学习相关的问题，换个数学问题试试！"})
            yield _send_event("done", {"reply": "我只回答数学学习相关的问题，换个数学数学问题试试！",
                                       "reasoning": "", "finished": False})
            return

        clean_message = router_inst._truncate(req.message or "")  # noqa: SLF001

        # 路由决策
        decision = router_inst.decide(req.difficulty, clean_message, task_type="chat")
        if not decision.usable:
            msg = f"⚠️ {decision.reason}"
            yield _send_event("error", {"message": msg})
            yield _send_event("done", {"reply": msg, "reasoning": "", "finished": False})
            return

        system = router_inst.CHAT_SYSTEM  # noqa: SLF001

        # 收集正文 token（用于组装完整回复）和 reasoning 片段
        reasoning_parts: list[str] = []
        in_think = False
        think_buffer = ""
        collected: list[str] = []

        try:
            token_queue: asyncio.Queue[str | None] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def _stream_worker() -> None:
                try:
                    for token in router_inst.chat_stream(decision, clean_message, system=system, temperature=0.3):  # noqa: SLF001
                        loop.call_soon_threadsafe(token_queue.put_nowait, token)
                finally:
                    loop.call_soon_threadsafe(token_queue.put_nowait, None)

            # 在线程池运行流式生成，不阻塞事件循环
            loop.run_in_executor(None, _stream_worker)

            while True:
                token = await token_queue.get()
                if token is None:
                    break

                collected.append(token)

                # 实时检测 <think> 标签状态
                think_buffer += token
                while "<think>" in think_buffer:
                    before, rest = think_buffer.split("</think>", 1)
                    if before:
                        # 前一段是 <think> 内容
                        reasoning_parts.append(before)
                        yield _send_event("reasoning", {"text": before})
                    think_buffer = rest
                    in_think = True

                if in_think and "</think>" in think_buffer:
                    # <think> 结束，清空缓冲区
                    after_close = think_buffer.split("</think>", 1)[1]
                    think_buffer = after_close
                    in_think = False
                    if think_buffer:
                        yield _send_event("token", {"text": think_buffer})
                        think_buffer = ""
                elif not in_think:
                    # <think> 外的内容直接发送
                    if think_buffer:
                        yield _send_event("token", {"text": think_buffer})
                        think_buffer = ""

            # 处理剩余缓冲区（理论上不应该有，但保险起见）
            if think_buffer:
                collected.append(think_buffer)
                if in_think:
                    reasoning_parts.append(think_buffer)
                    yield _send_event("reasoning", {"text": think_buffer})
                else:
                    yield _send_event("token", {"text": think_buffer})

        except Exception as exc:  # noqa: BLE001
            yield _send_event("error", {"message": str(exc)})
            yield _send_event("done", {"reply": "", "reasoning": "", "finished": False})
            return

        # 组装完整回复
        raw_text = "".join(collected)
        reasoning = "\n".join(reasoning_parts).strip()
        # 用通用解析清理残余 think 标签
        _, clean_reply = _split_think(raw_text)

        yield _send_event("done", {
            "reply": clean_reply,
            "reasoning": reasoning,
            "finished": False,
        })

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
