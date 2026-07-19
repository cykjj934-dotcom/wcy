"""Practice API：练题、判定、提示、变式、收藏。"""

from __future__ import annotations

import asyncio
import json as _json
from typing import Any, AsyncIterator

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .context import get_db
from .models import AnswerFeedback, AnswerRequest

router = APIRouter(prefix="/practice", tags=["practice"])


@router.get("/question")
def get_question(
    mode: str = "random", category: str | None = None,
    sub_category: str | None = None, qid: int | None = None,
) -> dict[str, Any]:
    db = get_db()
    from apex_web.core.practice import practice_data
    return practice_data(db, mode, category=category, sub_category=sub_category, qid=qid)


@router.get("/modules")
def get_modules() -> dict[str, Any]:
    """专项训练模块清单：题库大/小模块 + 学生自己的正确率与薄弱标记。

    练习页"专项"选择面板的数据源——学生直接看到每个模块有多少题可练、
    自己的近期正确率、哪些小模块薄弱，点选即进入专项训练。
    """
    from apex_web.core.practice import practice_modules
    return practice_modules(get_db())


@router.post("/answer")
def submit_answer(req: AnswerRequest) -> AnswerFeedback:
    """判题 + 记录（阻塞端点 → def 进线程池，不冻结事件循环）。

    allow_ai=True（练习页）时：本地规则/SymPy 无法精确判定的填空答案返回
    need_ai_grading=True，前端自动转 AI 判定；速练/模考/课程等即时场景传
    False，保持瞬时判定语义。
    """
    db = get_db()
    from apex_web.core.practice import check_answer, record_attempt
    import traceback as _tb

    try:
        fb = check_answer(db, req.qid, req.answer, allow_ai=req.allow_ai)
        xp = 0
        fsrs_info: dict[str, Any] | None = None
        if fb["correct"] is not None:
            raw = record_attempt(
                db, req.qid,
                is_correct=bool(fb["correct"]),
                mistake_type=None if fb["correct"] else fb.get("error_type"),
                user_answer=req.answer,
                duration_seconds=req.duration_seconds,
            )
            xp_val = raw.get("xp", 0)
            # v5.3: 安全处理多种返回类型 (int, XPResult, None)
            if hasattr(xp_val, 'xp') and xp_val.xp is not None:
                xp = int(xp_val.xp)
            elif isinstance(xp_val, (int, float)):
                xp = int(xp_val)
            else:
                xp = 0
            fsrs_info = raw.get("fsrs")

        return AnswerFeedback(
            **fb, xp=xp,
            fsrs_interval_days=(fsrs_info or {}).get("interval_days"),
            fsrs_next_review=(fsrs_info or {}).get("next_review"),
        )
    except Exception as e:
        from apex_logger import get_logger
        get_logger("apex.web").error("submit_answer failed: %s\n%s", e, _tb.format_exc())
        raise


# ── 解答题批改 ────────────────────────────────────────────────────
# 两个入口：SSE 流式（主路径，能看到推理过程）与阻塞式（回落）。
# 前端在 SSE 不可用时会退到阻塞版——此前**这个端点根本不存在**，回落直接
# 404，学生看到「批改请求失败」。反向代理若未关缓冲、或企业网络掐了
# text/event-stream，SSE 就是不通的，那时回落是唯一的路，不能是死路。


def _grade_solution_blocking(db: Any, req: AnswerRequest) -> dict[str, Any]:
    """非流式批改：与 SSE 版同一套 prompt / 解析 / 入库口径。"""
    from apex_web.core.cockpit import get_airouter, _extract_json  # noqa: PLC0415
    from apex_web.core.practice import _build_grade_prompt, record_attempt  # noqa: PLC0415

    prompt_data = _build_grade_prompt(db, req.qid, req.answer)
    if prompt_data.get("need_self_review"):
        return prompt_data

    router_obj = get_airouter()
    decision = router_obj.decide(4, task_type="judge")
    fallback = {
        "ok": True, "need_self_review": True, "score": None,
        "standard_answer": prompt_data.get("standard_answer", ""),
        "reference": prompt_data.get("reference", ""),
    }
    if not decision.usable:
        return {**fallback, "reason": "AI 引擎离线，请对照参考答案自评"}

    try:
        text, _reasoning = router_obj._complete(  # noqa: SLF001
            decision, prompt_data["prompt"], system=prompt_data["system"],
            temperature=0.2, use_cache=False)
    except Exception as exc:  # noqa: BLE001
        return {**fallback, "reason": f"批改服务暂时不可用：{exc}"}

    parsed = _extract_json(text) or {}
    try:
        score = max(0, min(100, int(parsed.get("score"))))
    except (TypeError, ValueError):
        return {**fallback, "reason": "AI 输出无法解析，请对照参考答案自评"}

    is_correct = bool(parsed.get("is_correct", score >= 60))
    error_type = parsed.get("error_type") or None
    raw = record_attempt(db, req.qid, is_correct=is_correct, mistake_type=error_type,
                         user_answer=req.answer, duration_seconds=req.duration_seconds)
    xp_val = raw.get("xp", 0)
    fsrs_info = raw.get("fsrs") or {}
    return {
        "ok": True, "need_self_review": False,
        "score": score, "is_correct": is_correct,
        "error_type": error_type if not is_correct else None,
        "steps": [s for s in (parsed.get("steps") or []) if isinstance(s, dict)],
        "summary": str(parsed.get("summary") or "").strip(),
        "standard_answer": prompt_data.get("standard_answer", ""),
        "reference": prompt_data.get("reference", ""),
        "xp": int(getattr(xp_val, "xp", xp_val) or 0),
        "fsrs_interval_days": fsrs_info.get("interval_days"),
        "fsrs_next_review": fsrs_info.get("next_review"),
    }


@router.post("/grade-solution")
def grade_solution(req: AnswerRequest) -> dict[str, Any]:
    """解答题 AI 批改（阻塞式）。SSE 不可用时前端回落到这里。

    普通 def：内部是同步阻塞调用（AI 请求 + SQLite），放事件循环上会卡全站，
    交给 AnyIO 线程池执行。
    """
    return _grade_solution_blocking(get_db(), req)


@router.post("/grade-solution/stream")
async def grade_solution_stream(req: AnswerRequest) -> StreamingResponse:
    """解答题 AI 批改 SSE 流式版本。

    前端用 fetch+ReadableStream 订阅，实时看到模型推理 token；
    推理完毕后发送最终 JSON result event，前端完成评分展示和成绩记录。

    Event 格式（每条均以 "data: <json>\\n\\n" 推送）：
      - type="token"   payload={"text": "..."} —— 逐 token 推理文本
      - type="result"  payload={...grade_result...} —— 最终完整结果
      - type="error"   payload={"message": "..."} —— 出错
    """
    db = get_db()
    from apex_web.core.practice import _build_grade_prompt, record_attempt  # noqa: PLC0415

    async def event_stream() -> AsyncIterator[str]:
        def _send(type_: str, payload: Any) -> str:
            return f"data: {_json.dumps({'type': type_, 'payload': payload}, ensure_ascii=False)}\n\n"

        # 准备 prompt
        try:
            prompt_data = await asyncio.to_thread(_build_grade_prompt, db, req.qid, req.answer)
        except Exception as exc:  # noqa: BLE001
            yield _send("error", {"message": str(exc)})
            return

        if prompt_data.get("need_self_review"):
            yield _send("result", prompt_data)
            return

        prompt: str = prompt_data["prompt"]
        system: str = prompt_data["system"]

        # 流式推理
        from apex_web.core.cockpit import get_airouter, _extract_json

        router_obj = get_airouter()
        decision = router_obj.decide(4, task_type="judge")
        if not decision.usable:
            yield _send("result", {
                "ok": True, "need_self_review": True, "score": None,
                "standard_answer": prompt_data.get("standard_answer", ""),
                "reference": prompt_data.get("reference", ""),
                "reason": "AI 引擎离线，请对照参考答案自评",
            })
            return

        collected: list[str] = []
        # 断连取消：与 /cockpit/stream 同一机制——客户端断开时置位，worker
        # 停止消费上游流，供应商侧随即中止生成（防推理槽被断连打满）。
        import threading
        cancel = threading.Event()
        try:
            event_queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()
            loop = asyncio.get_event_loop()

            def _stream_worker() -> None:
                try:
                    # chat_stream 产出 ("token"|"reasoning", 文本) 事件；
                    # 最终 JSON 只从正文 token 里解析（思维链可能含花括号）。
                    for kind, text in router_obj.chat_stream(decision, prompt, system=system, temperature=0.2):
                        if cancel.is_set():
                            break
                        if kind == "token":
                            collected.append(text)
                        loop.call_soon_threadsafe(event_queue.put_nowait, (kind, text))
                except Exception as exc:  # noqa: BLE001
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
                    yield _send("error", {"message": text})
                    return
                yield _send(kind, {"text": text})

        except Exception as exc:  # noqa: BLE001
            yield _send("error", {"message": str(exc)})
            return
        finally:
            cancel.set()

        # 解析最终 JSON
        raw_text = "".join(collected)
        parsed = _extract_json(raw_text) or {}
        try:
            score = max(0, min(100, int(parsed.get("score"))))
        except (TypeError, ValueError):
            yield _send("result", {
                "ok": True, "need_self_review": True, "score": None,
                "standard_answer": prompt_data.get("standard_answer", ""),
                "reference": prompt_data.get("reference", ""),
                "reason": "AI 输出无法解析，请对照参考答案自评",
            })
            return

        is_correct = bool(parsed.get("is_correct", score >= 60))
        error_type = parsed.get("error_type") or None
        steps = [s for s in (parsed.get("steps") or []) if isinstance(s, dict)]
        result: dict[str, Any] = {
            "ok": True, "need_self_review": False,
            "score": score, "is_correct": is_correct,
            "error_type": error_type if not is_correct else None,
            "steps": steps, "summary": str(parsed.get("summary") or "").strip(),
            "standard_answer": prompt_data.get("standard_answer", ""),
            "reference": prompt_data.get("reference", ""),
            "xp": 0,
        }
        raw = await asyncio.to_thread(
            record_attempt, db, req.qid,
            is_correct=is_correct,
            mistake_type=error_type,
            user_answer=req.answer,
            duration_seconds=req.duration_seconds,
        )
        xp_val = raw.get("xp", 0)
        result["xp"] = int(getattr(xp_val, "xp", xp_val) or 0)
        fsrs_info = raw.get("fsrs") or {}
        result["fsrs_interval_days"] = fsrs_info.get("interval_days")
        result["fsrs_next_review"] = fsrs_info.get("next_review")
        yield _send("result", result)

    return StreamingResponse(
        event_stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── 步骤等价本地校验（SymPy AST，零延迟零 GPU）────────────────────────

class StepCheckRequest(BaseModel):
    expr_prev: str   # E_n：第 n 步表达式（LaTeX 或 SymPy 字符串）
    expr_curr: str   # E_{n+1}：第 n+1 步表达式
    variables: list[str] = ["x", "y", "z", "n", "a", "b", "c"]


class StepCheckResult(BaseModel):
    equivalent: bool
    method: str        # "sympy_simplify" | "numeric_sample" | "fallback_text"
    confidence: float  # 0.0 ~ 1.0
    message: str


@router.post("/step-check", response_model=StepCheckResult)
def step_check_api(req: StepCheckRequest) -> StepCheckResult:
    """本地 SymPy 步骤等价校验（零延迟，零 GPU 消耗）。

    判断两步之间是否数学等价：E_{n+1} 是否是 E_n 的等价变形。
    用于练习页面「逐步批改」功能的实时反馈。
    """
    from apex_web.core.step_checker import check_step_equivalence
    result = check_step_equivalence(req.expr_prev, req.expr_curr, req.variables)
    return StepCheckResult(**result)


class SelfGradeRequest(BaseModel):
    qid: int
    answer: str = ""
    is_correct: bool = False
    duration_seconds: float | None = None


@router.post("/self-grade", include_in_schema=False)
def self_grade_api(req: SelfGradeRequest) -> dict[str, Any]:
    """解答题自评落库（AI 离线时的兜底：学生对照参考答案自行判定）。"""
    db = get_db()
    from apex_web.core.practice import record_attempt

    raw = record_attempt(
        db, req.qid, is_correct=req.is_correct,
        mistake_type=None if req.is_correct else "步骤缺失",
        user_answer=req.answer, duration_seconds=req.duration_seconds,
    )
    xp_val = raw.get("xp", 0)
    return {"ok": True, "xp": int(getattr(xp_val, "xp", xp_val) or 0)}


class GenerateRequest(BaseModel):
    category: str = ""
    sub_category: str = ""
    count: int = 3


_STUDENT_DAILY_GEN_CAP = 20  # 学生每日 AI 出题上限（防低质量题灌爆共享题库）


@router.post("/generate")
def generate_questions_api(req: GenerateRequest) -> dict[str, Any]:
    """小模块没题时 AI 现场出题（20-60 秒）。

    生成的题目永久入库（source='ai_generated'），带避重 prompt + 入库前查重
    + 答案自洽校验；同一模块 30 秒冷却。学生可触发（题是共享内容、空模块
    出题是核心体验），但受每日配额限制——共享题库的批量灌入只留给管理员。
    """
    from apex_web.core.ai_generate import generate_for_topic
    from .context import get_current_user, get_main_db

    main_db = get_main_db()
    user = get_current_user() or {}
    if user.get("role") != "admin":
        import datetime as _dt
        quota_key = f"genquota:{user.get('id', 0)}:{_dt.date.today().isoformat()}"
        row = main_db.query_one("SELECT value FROM system_config WHERE key = ?", (quota_key,))
        used = int(row["value"]) if row and str(row["value"]).isdigit() else 0
        if used >= _STUDENT_DAILY_GEN_CAP:
            return {"ok": False, "created": 0, "ids": [],
                    "reason": f"今日 AI 出题次数已用完（{_STUDENT_DAILY_GEN_CAP} 次/天）。"
                              "可以先练现有题目，或请老师补充题库"}
        main_db.execute(
            "INSERT INTO system_config (key, value, updated_at) VALUES (?,?,datetime('now')) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (quota_key, str(used + 1)),
        )

    result = generate_for_topic(
        main_db,
        category=req.category, sub_category=req.sub_category or None,
        count=max(1, min(5, req.count)),
    )
    return result


@router.get("/topics")
def get_topics() -> dict[str, Any]:
    """按当前用户学习阶段返回 AI 训练舱可选主题（高一二隐藏未学内容）。"""
    from apex_web.core.grade import allowed_topics, current_stage
    return {"stage": current_stage(), "topics": allowed_topics()}


@router.get("/question/{qid}/enrichment")
async def get_enrichment(qid: int, user_answer: str = Query(default="")) -> dict[str, Any]:
    """答错后的 AI 富化（反例 + CMO 思维导图）。"""
    from apex_db.crud import questions as questions_crud
    from apex_web.core.practice import generate_counterexample, get_cmo_mindmap

    db = get_db()
    question = questions_crud.get(db, qid)
    result: dict[str, Any] = {"counterexample": None, "cmo_mindmap": None}
    if question is None or not user_answer.strip():
        return result

    standard = (question.answer or "").strip()

    async def _counter() -> None:
        result["counterexample"] = await asyncio.to_thread(
            generate_counterexample, question.content, standard, user_answer,
        )

    async def _mindmap() -> None:
        if (question.difficulty or 0) >= 0.7 and question.category in (
                "函数与导数", "数列", "不等式"):
            result["cmo_mindmap"] = await asyncio.to_thread(
                get_cmo_mindmap, question.content, question.category,
            )

    await asyncio.gather(_counter(), _mindmap(), return_exceptions=True)
    return result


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


# ── 收藏（每用户独立，存各自库 system_config，键 fav:{qid}）────────

@router.post("/favorite/{qid}")
def toggle_favorite(qid: int) -> dict[str, Any]:
    """收藏/取消收藏（toggle）。"""
    from apex_db.crud.reviews import get_config, set_config

    db = get_db()
    key = f"fav:{qid}"
    now_fav = get_config(db, key, "") != "1"
    set_config(db, key, "1" if now_fav else "0")
    return {"ok": True, "favorited": now_fav}


@router.get("/favorites")
def list_favorites() -> dict[str, Any]:
    """收藏列表（含题卡数据，可直接点开重练）。"""
    from apex_web.core.practice import parse_options

    db = get_db()
    rows = db.query_all(
        "SELECT key FROM system_config WHERE key LIKE 'fav:%' AND value = '1'")
    qids = []
    for r in rows:
        try:
            qids.append(int(r["key"].split(":", 1)[1]))
        except (ValueError, IndexError):
            continue
    items = []
    if qids:
        placeholders = ",".join("?" * len(qids))
        qrows = db.query_all(
            "SELECT id, content, answer, category, sub_category, difficulty, question_type, options "
            f"FROM questions WHERE id IN ({placeholders})", tuple(qids))
        for q in qrows:
            stars = max(1, min(5, round((q.get("difficulty") or 0.5) * 5)))
            items.append({
                "id": q["id"], "content": q["content"], "category": q.get("category") or "",
                "difficulty_stars": "★" * stars,
                "question_type": q.get("question_type") or "fill",
                "options": parse_options(q.get("options")),
            })
    return {"count": len(items), "items": items}
