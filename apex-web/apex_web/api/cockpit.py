"""Cockpit API：AI 训练舱。

路由由 core.cockpit.AIRouter 负责（v7.0 纯云端瀑布链）：
  * 出题 / 判题 / 对话 → 云端 API（GLM 免费主力 → DeepSeek → Gemini 逐档降级）
  * 数学最终答案 → SymPy 精确裁决
  * 全不可用 → AIUpstreamError 学生可读文案，不崩、不 500

并发模型：阻塞端点用普通 def（FastAPI 自动调度进线程池），避免同步
httpx/SQLite 冻结事件循环；SSE 端点保持 async + run_in_executor。
"""

from __future__ import annotations

import asyncio
import json as _json
from typing import Any, AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.cockpit import get_airouter
from .models import CockpitRequest, CockpitResponse

router = APIRouter(prefix="/cockpit", tags=["cockpit"])

# ── 引导模式 system prompt 追加指令 ────────────────────────────────
GUIDED_SUFFIX = (
    "\n\n【引导模式已开启】你是一位苏格拉底式数学导师。规则：\n"
    "1. 不直接给出答案，通过提问引导学生自己发现解题路径\n"
    "2. 每次只问一个小问题，等待学生回答\n"
    "3. 提示阶梯：学生第一次卡住 → 给方向性提示（该看哪个条件）；"
    "第二次卡住 → 给方法提示（用什么定理/变形）；仍然卡住 → 给出关键一步，"
    "但把收尾留给学生\n"
    "4. 学生若明确说「直接告诉我答案」，先给一条最小提示并确认一次；"
    "学生再次坚持才给完整解答，并附一道同型小题让学生自己做\n"
    "5. 用平实的语气肯定学生推理中正确的部分，指出偏差时对事不对人\n"
    "6. 当学生得出正确答案时，请学生用一句话总结方法要点"
)


def _get_router():
    """使用全局 AIRouter 单例，确保缓存和监控数据跨请求持久化。"""
    return get_airouter()


@router.get("/status")
def cockpit_status() -> dict[str, Any]:
    """训练舱引擎状态徽标：当前引擎、云端/本地可用性、降级与延迟。

    数据全部来自 AIRouter.health_report()（设置页同源），
    Ollama 探测结果在核心层有 TTL 缓存，不会每次刷新都真发 HTTP。
    """
    r = _get_router()
    hr = r.health_report()
    load = hr["load"]["overall"]
    return {
        "engine": hr["engine"],
        "api_ready": hr["api"]["ready"],
        "api_provider": hr["api"]["provider"] if hr["api"]["ready"] else None,
        "ollama_ready": hr["ollama"]["ready"],
        "degraded": r._monitor.is_degraded(),  # noqa: SLF001
        "avg_ms": load.get("avg_ms"),
        "error_rate": load.get("error_rate"),
    }


@router.post("/")
def cockpit(req: CockpitRequest) -> CockpitResponse:
    """AI 训练舱主入口（阻塞端点 → 普通 def 进线程池）。

    - message 为空 → 出题
    - message 非空 + 历史里有题 → 判题
    - message 非空 + 无题 → 自由问答

    异常契约：核心层全部失败抛 AIUpstreamError（RuntimeError 子类），此处
    统一转为学生可读提示。此前 429/401 等 HTTPStatusError 裸穿到中间件，
    学生看到的是 500"服务器内部错误"。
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
                degraded=bool(decision and decision.degraded),
            )
        result = router_inst.free_chat(req.difficulty, req.message,
                                        system=(router_inst.CHAT_SYSTEM + GUIDED_SUFFIX if req.guided_mode else None))
        decision = result.get("decision")
        model_info = f"{decision.provider.upper()}: {decision.model}" if decision else None
        return CockpitResponse(
            reply=result["reply"],
            reasoning=result.get("reasoning"),
            finished=False,
            model_source=model_info,
            degraded=bool(decision and decision.degraded),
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


@router.post("/stream")
async def free_chat_stream(req: ChatStreamRequest) -> StreamingResponse:
    """自由问答 SSE 流式版本（打字机效果）。

    Event 格式（每条均以 "data: <json>\\n\\n" 推送）：
      - type="reasoning"  payload={"text": "..."}  —— 思维链（云端 reasoning_content 直转）
      - type="token"      payload={"text": "..."}  —— 逐 token 正文
      - type="done"       payload={"reply": "...", "reasoning": "...", "finished": bool}
      - type="error"      payload={"message": "..."}

    v7.1：删除旧的 <think> 标签扫描状态机——它按闭标签拆包检测开标签，
    流式半包必抛 ValueError 且开标签泄漏进展示文本；纯云端后思维链走
    OpenAI 兼容的 reasoning_content 字段，chat_stream 已产出带类型事件，
    这里逐条直转即可。
    """
    router_inst = _get_router()

    async def event_stream() -> AsyncIterator[str]:
        # 防注入检测（与 AIRouter 内部逻辑保持一致）
        if req.message and router_inst._looks_like_injection(req.message):  # noqa: SLF001
            msg = "我只回答数学学习相关的问题，换个数学问题试试！"
            yield _send_event("error", {"message": msg})
            yield _send_event("done", {"reply": msg, "reasoning": "", "finished": False})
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
        if req.guided_mode:
            system = system + GUIDED_SUFFIX

        collected: list[str] = []
        reasoning_parts: list[str] = []

        # 断连取消：客户端断开 SSE 时 Starlette 会在 yield 处抛 GeneratorExit/
        # CancelledError——worker 线程感知不到，会把整段推理流吃完才退出。
        # finally 里置 cancel 事件，worker 在下一个事件处 break：生成器关闭 →
        # 底层 httpx 流式连接关闭 → 供应商侧随即中止生成。
        import threading
        cancel = threading.Event()
        try:
            event_queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def _stream_worker() -> None:
                try:
                    for event in router_inst.chat_stream(decision, clean_message, system=system, temperature=0.3):
                        if cancel.is_set():
                            break
                        loop.call_soon_threadsafe(event_queue.put_nowait, event)
                except Exception as exc:  # noqa: BLE001 - 传回事件循环统一报错
                    loop.call_soon_threadsafe(event_queue.put_nowait, ("error", str(exc)))
                finally:
                    loop.call_soon_threadsafe(event_queue.put_nowait, None)

            loop.run_in_executor(None, _stream_worker)

            while True:
                item = await event_queue.get()
                if item is None:
                    break
                kind, text = item
                if kind == "error":
                    yield _send_event("error", {"message": text})
                    yield _send_event("done", {"reply": "".join(collected),
                                               "reasoning": "\n".join(reasoning_parts).strip(),
                                               "finished": False})
                    return
                if kind == "reasoning":
                    reasoning_parts.append(text)
                    yield _send_event("reasoning", {"text": text})
                else:
                    collected.append(text)
                    yield _send_event("token", {"text": text})
        finally:
            cancel.set()

        yield _send_event("done", {
            "reply": "".join(collected).strip(),
            "reasoning": "\n".join(reasoning_parts).strip(),
            "finished": False,
            # chat_stream 运行时降级会就地改写 decision——这里拿到的是实际服务者
            "engine": {"provider": decision.provider, "model": decision.model,
                       "degraded": bool(decision.degraded)},
        })

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
