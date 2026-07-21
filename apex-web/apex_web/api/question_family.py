"""题目管理 API：题目 CRUD、母题树、配图、文档解析导入（管理员）。

v5 移除了同步阻塞的 AI 改题端点（/{qid}/ai-variants）：
现场生成逐题阻塞几十秒，不适合请求路径；变式需求走本地 apex-variant 规则生成。
配图：真题级自动生成（强模型算结构化坐标规格 → 确定性渲染），管理员亦可人工上传覆盖。
POST /regenerate-figures 批量重生成存量配图（安全替换，后台跑）。
"""
from __future__ import annotations

import threading
import time
from typing import Any
from apex_db import Database
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from .auth import require_admin
from .context import get_db, get_main_db

router = APIRouter(prefix="/questions", tags=["question-family"])




class QuestionUpsertRequest(BaseModel):
    content: str = ""
    answer: str = ""
    category: str = ""
    sub_category: str = ""
    difficulty_stars: int | None = None   # 1-5 星（前端口径）
    question_type: str = "fill"           # fill/single_choice/multi_choice/solution
    options: list[dict[str, str]] = []    # [{key,text}]，仅选择题


_VALID_QTYPES = {"fill", "single_choice", "multi_choice", "solution"}


def _validate_upsert(req: QuestionUpsertRequest, *, require_content: bool) -> dict:
    """校验并归一化题目编辑请求，返回可入库字段字典。"""
    import json as _json

    if require_content and not req.content.strip():
        raise HTTPException(422, "题干不能为空")
    if req.question_type not in _VALID_QTYPES:
        raise HTTPException(422, f"非法题型：{req.question_type}")

    fields: dict = {}
    if req.content.strip():
        fields["content"] = req.content.strip()
    if req.answer.strip():
        fields["answer"] = req.answer.strip()
    fields["category"] = req.category.strip()
    fields["sub_category"] = req.sub_category.strip()
    fields["question_type"] = req.question_type
    if req.difficulty_stars is not None:
        stars = max(1, min(5, int(req.difficulty_stars)))
        fields["difficulty"] = stars / 5.0

    if req.question_type in ("single_choice", "multi_choice"):
        opts = []
        keys = set()
        for i, o in enumerate(req.options):
            key = (o.get("key") or chr(ord("A") + i)).strip().upper()[:1]
            text = (o.get("text") or "").strip()
            if not text:
                continue
            keys.add(key)
            opts.append({"key": key, "text": text})
        if len(opts) < 2:
            raise HTTPException(422, "选择题至少需要 2 个非空选项")
        ans_letters = {c for c in (req.answer or "").upper() if c.isalpha()}
        if require_content or req.answer.strip():
            if not ans_letters or not ans_letters <= keys:
                raise HTTPException(422, f"答案 {req.answer!r} 与选项 {sorted(keys)} 不匹配")
            if req.question_type == "single_choice" and len(ans_letters) != 1:
                raise HTTPException(422, "单选题答案必须恰好一个选项")
        fields["options"] = _json.dumps(opts, ensure_ascii=False)
    else:
        fields["options"] = "[]"
    return fields


@router.post("")
def create_question(req: QuestionUpsertRequest) -> dict[str, Any]:
    """新增题目（管理员）。选择题需带 options 与字母答案。"""
    admin = require_admin()
    from apex_db.crud import questions as questions_crud
    from apex_db.models import Question

    if not req.answer.strip():
        raise HTTPException(422, "答案不能为空")
    fields = _validate_upsert(req, require_content=True)
    qid = questions_crud.create(get_main_db(), Question(
        content=fields["content"], answer=fields.get("answer", ""),
        category=fields["category"], sub_category=fields["sub_category"],
        difficulty=fields.get("difficulty", 0.5), source="manual",
        question_type=fields["question_type"], options=fields["options"],
    ))
    from ..core.audit import audit_log
    audit_log(get_main_db(), admin, "question.create", target=str(qid),
              detail=fields["content"][:60])
    from ..core.courses import auto_generate_question_figure
    auto_generate_question_figure(get_main_db(), qid, fields["content"])
    return {"ok": True, "id": qid}


@router.patch("/{qid:int}")
def update_question(qid: int, req: QuestionUpsertRequest) -> dict[str, Any]:
    """编辑题目（管理员）：题干/答案/分类/难度/题型/选项。"""
    admin = require_admin()
    from apex_db.crud import questions as questions_crud

    db = get_main_db()
    if not db.query_one("SELECT id FROM questions WHERE id=?", (qid,)):
        raise HTTPException(404, "题目不存在")
    fields = _validate_upsert(req, require_content=False)
    questions_crud.update(db, qid, **fields)
    from ..core.audit import audit_log
    audit_log(db, admin, "question.update", target=str(qid),
              detail="字段：" + ",".join(sorted(fields)))
    return {"ok": True}


# ── 重复题治理 ────────────────────────────────────────────────────
# 注意路由顺序：必须注册在 `/{qid}` 之前，否则 "duplicates" 会先被那条
# 路由捕获、按 int 解析失败返回 422。


class PurgeDuplicatesRequest(BaseModel):
    ids: list[int]


@router.get("/duplicates")
def list_duplicates() -> dict[str, Any]:
    """扫描题库重复项，分「确定」与「疑似」两档（管理员）。

    确定档可一键清理；疑似档只列不删——实测本库 72 对「相似度 ≥0.9」里
    大多是**真正不同的题**（`AB=2` 与 `AB=2√2`、`∠ABC=90°` 与 `60°`），
    按相似度自动删会毁掉几十道合法题目。
    """
    require_admin()
    from ..core.dedup import scan_duplicates
    return {"ok": True, **scan_duplicates(get_main_db())}


@router.post("/duplicates/purge")
def purge_duplicates(req: PurgeDuplicatesRequest) -> dict[str, Any]:
    """删除指定的重复题（管理员）。

    只接受**显式 id 列表**，不接受"删掉所有疑似重复"这类批量指令——
    删题不可逆，必须由人对每一条负责。服务端会重新扫描核对：只有仍处于
    「确定重复」档、且不是该组保留项的 id 才会被删。
    """
    admin = require_admin()
    db = get_main_db()
    from ..core.dedup import scan_duplicates
    scan = scan_duplicates(db)
    deletable = {qid for g in scan["certain"] for qid in g["drop"]}

    requested = {int(i) for i in req.ids}
    allowed = sorted(requested & deletable)
    refused = sorted(requested - deletable)

    from ..core.audit import audit_log
    for qid in allowed:
        row = db.query_one("SELECT content FROM questions WHERE id=?", (qid,))
        with db.transaction() as conn:
            conn.execute("DELETE FROM exam_paper_questions WHERE question_id=?", (qid,))
            conn.execute("DELETE FROM questions WHERE parent_id=?", (qid,))
            conn.execute("DELETE FROM questions WHERE id=?", (qid,))
        audit_log(db, admin, "question.dedup_purge", target=str(qid),
                  detail=str((row or {}).get("content", ""))[:60])
    return {"ok": True, "deleted": allowed, "refused": refused}


@router.delete("/{qid:int}")
def delete_question(qid: int) -> dict[str, Any]:
    """删除题目（管理员）。子题一并删除；试卷引用一并摘除。

    路径类型约束 `{qid:int}`（非纯 `{qid}`）是硬性要求：本路由注册在文件早段，
    若不限定类型，后面所有具名 DELETE 路由（/regenerate-figures、
    /tag-knowledge、/generate-answers、/expand-questions……）都会被这里的
    通配段先抢先匹配（Starlette 按注册顺序 + 路径样式匹配，方法相同时不看
    类型），"expand-questions" 当 qid 转 int 失败 → 422，而不是路由到真正的
    处理函数。**实测确认过**：重生成配图/知识点标注/AI补答案的"停止"按钮
    在修复前全部这样悄悄失效——用户点了以为任务在停，其实请求从未到达
    对应的取消逻辑。类型约束让路由匹配阶段直接跳过此路由，与后面路由的
    注册顺序无关，是比"记得写在前面"更根本的修法。"""
    admin = require_admin()
    db = get_main_db()
    row = db.query_one("SELECT id, content FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    with db.transaction() as conn:
        conn.execute("DELETE FROM exam_paper_questions WHERE question_id=?", (qid,))
        conn.execute("DELETE FROM questions WHERE parent_id=?", (qid,))
        conn.execute("DELETE FROM questions WHERE id=?", (qid,))
    from ..core.audit import audit_log
    audit_log(db, admin, "question.delete", target=str(qid),
              detail=str(row.get("content", ""))[:60])
    return {"ok": True}


@router.get("/{qid}/detail")
def question_detail(qid: int) -> dict[str, Any]:
    """题目完整数据（管理员编辑用，含答案与选项）。"""
    require_admin()
    from apex_web.core.practice import parse_options

    row = get_main_db().query_one(
        "SELECT id, content, answer, category, sub_category, difficulty, question_type, options "
        "FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    row = dict(row)
    row["options"] = parse_options(row.get("options"))
    row["difficulty_stars"] = max(1, min(5, round((row.get("difficulty") or 0.5) * 5)))
    row["question_type"] = row.get("question_type") or "fill"
    return row


# ── 题目人工配图 ──────────────────────────────────────────────────


@router.post("/{qid}/figure")
async def upload_figure(qid: int, file: UploadFile = File(...)) -> dict[str, Any]:
    """为题目上传精确配图（仅管理员），替换旧图。"""
    require_admin()
    from ..core import courses as content
    ext = content.safe_figure_ext(file.filename or "")
    if ext is None:
        raise HTTPException(422, "配图仅支持 png / jpg / webp / svg")
    filename = content.new_video_filename(ext)
    dest = content.figures_dir() / filename
    size = 0
    try:
        with open(dest, "wb") as fh:
            while True:
                chunk = await file.read(4 * 1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > content.MAX_FIGURE_BYTES:
                    raise HTTPException(413, "配图超过 10MB 上限")
                fh.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    if size == 0 or not content.set_question_figure(get_main_db(), qid, filename):
        dest.unlink(missing_ok=True)
        raise HTTPException(404 if size else 422, "题目不存在" if size else "文件为空")
    return {"ok": True}


@router.get("/{qid}/figure")
def serve_figure(qid: int):
    from fastapi.responses import FileResponse
    from ..core import courses as content
    db = get_main_db()
    filename = content.get_question_figure(db, qid)
    if not filename:
        # 子题（变式）通常没有自己的配图 → 回落母题配图（母子共享，免重复生成）
        row = db.query_one("SELECT parent_id FROM questions WHERE id=?", (qid,))
        parent_id = row.get("parent_id") if row else None
        if parent_id:
            filename = content.get_question_figure(db, int(parent_id))
    if not filename:
        raise HTTPException(404, "该题无配图")
    p = content.figure_path(filename)
    if p is None or not p.is_file():
        raise HTTPException(404, "配图文件不存在")
    return FileResponse(p, media_type=content.FIGURE_MIME.get(p.suffix.lower(), "image/png"),
                        headers={"Cache-Control": "private, max-age=86400"})


@router.post("/{qid}/generate-figure")
def generate_figure_now(qid: int) -> dict[str, Any]:
    """管理员：立即为单题生成/重生成配图（auto_plot 秒回；AI 规格管线最长约 60s）。"""
    require_admin()
    from ..core import courses as content
    db = get_main_db()
    row = db.query_one("SELECT content FROM questions WHERE id=?", (qid,))
    if not row:
        raise HTTPException(404, "题目不存在")
    ok = content.auto_generate_question_figure(db, qid, row["content"] or "", force=True)
    return {"ok": bool(ok),
            "message": "配图已生成" if ok else "未能生成：题面不含可精确绘制的图形（或未引用配图）"}


@router.delete("/{qid}/figure")
def remove_figure(qid: int) -> dict[str, Any]:
    require_admin()
    from ..core import courses as content
    if not content.delete_question_figure(get_main_db(), qid):
        raise HTTPException(404, "该题无配图")
    return {"ok": True}



@router.post("/import/parse")
def import_parse(
    file: UploadFile | None = File(default=None),
    text: str = Form(default=""),
    use_ai: bool = Form(default=True),
) -> dict[str, Any]:
    """上传文档（txt/md/docx/pdf）或粘贴文本 → 解析出题目预览列表（不入库）。

    整个端点走线程池（def）：文本抽取里的扫描件 OCR 是阻塞视觉 API 调用，
    此前跑在事件循环上会冻结全站。
    """
    require_admin()
    from apex_web.core.doc_import import MAX_UPLOAD_BYTES, extract_text_with_vision_fallback, parse_document

    raw_text = (text or "").strip()
    if file is not None and file.filename:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        file.file.close()
        try:
            raw_text = extract_text_with_vision_fallback(file.filename, data)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    if not raw_text:
        raise HTTPException(422, "请上传文件或粘贴文本")
    return parse_document(raw_text, use_ai=use_ai)


class ImportCommitRequest(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    paper: dict[str, Any] | None = None   # 非空时同时组成档案卷 {title, year, paper_type}


@router.post("/import/commit")
def import_commit(req: ImportCommitRequest) -> dict[str, Any]:
    """把预览确认后的题目入库（可选同时组成档案卷）。

    纯题目（无答案）也能入库：入库后自动触发 AI 补答案后台任务，
    补全前这些题不进练习出题池。AI 未配置时任务不启动，qbank 的
    「AI 补答案」按钮可稍后手动触发。
    """
    require_admin()
    from apex_web.core.doc_import import commit_import

    if not req.items:
        raise HTTPException(422, "没有可入库的题目")
    result = commit_import(get_main_db(), req.items, paper=req.paper)
    pending = result.get("answers_pending_ids") or []
    ai_ok = False
    try:
        from ..core.cockpit import get_airouter
        ai_ok = get_airouter().decide(3, task_type="generate").usable
    except Exception:  # noqa: BLE001
        ai_ok = False
    if pending:
        result["answer_job_started"] = _start_answer_backfill(list(pending)) if ai_ok else False
    # 新题入库即自动标注知识点——不标注的题在认知诊断里等于不存在，
    # 靠人工记得点按钮不现实，必须挂在入库这个必经路径上。
    created = result.get("question_ids") or []
    if created and ai_ok:
        result["kp_job_started"] = _start_kp_tagging(list(created))
    return result


@router.get("/missing-figures")
def missing_figures() -> list[dict[str, Any]]:
    """缺图题清单（管理员）：题干说"如图"却没有配图——这些题已从出题池排除，补图即回归。"""
    require_admin()
    from apex_web.core.practice import _FIGURE_KEYWORDS

    db = get_main_db()
    like = " OR ".join("content LIKE ?" for _ in _FIGURE_KEYWORDS)
    rows = db.query_all(
        f"SELECT id, content, category, sub_category FROM questions "
        f"WHERE ({like}) AND id NOT IN (SELECT question_id FROM question_figures) "
        "ORDER BY id DESC LIMIT 200",
        tuple(f"%{kw}%" for kw in _FIGURE_KEYWORDS),
    )
    return [
        {"id": r["id"], "content": (r["content"] or "")[:150],
         "category": r.get("category") or "", "sub_category": r.get("sub_category") or ""}
        for r in rows
    ]


@router.get("/family-tree")
def get_family_tree() -> list[dict[str, Any]]:
    """返回所有母题（parent_id IS NULL）及其子题列表。"""
    db = get_db()

    # 确保列存在
    try:
        db.execute("ALTER TABLE questions ADD COLUMN parent_id INTEGER DEFAULT NULL", ())
    except Exception:
        pass

    try:
        parents = db.query_all(
            "SELECT id, content, category, difficulty FROM questions "
            "WHERE parent_id IS NULL ORDER BY id DESC LIMIT 200",
            ()
        )
    except Exception:
        parents = db.query_all(
            "SELECT id, content, category, difficulty FROM questions ORDER BY id DESC LIMIT 200", ()
        )

    result = []
    for p in parents:
        try:
            children = db.query_all(
                "SELECT id, content, category FROM questions WHERE parent_id=? ORDER BY id",
                (p["id"],)
            )
        except Exception:
            children = []
        result.append({
            "id": p["id"],
            "content": (p["content"] or "")[:100],
            "category": p.get("category") or "",
            "difficulty": p.get("difficulty") or 3,
            "children": [
                {"id": c["id"], "content": (c["content"] or "")[:80], "category": c.get("category") or ""}
                for c in children
            ],
        })

    # 母题配图标记（缩略图展示用）；题面已截断，不做 figure_json 识别
    if result:
        marks = ",".join("?" * len(result))
        try:
            have = {int(r["question_id"]) for r in db.query_all(
                f"SELECT question_id FROM question_figures WHERE question_id IN ({marks})",
                tuple(p["id"] for p in result))}
        except Exception:
            have = set()
        for p in result:
            p["has_figure"] = p["id"] in have
            p["figure_qid"] = p["id"]

    return result


# ── 批量重生成配图（管理员） ─────────────────────────────────────
# 存量配图多为早期烂图（通用示意图/旧 AI 图）。填好 API Key（云端 GLM 更稳）或用本地
# 模型后，一键安全重生成：新图成功才覆盖旧图，失败保留旧图，绝不把题变无图。
_figure_job: dict[str, Any] = {"running": False, "total": 0, "done": 0,
                               "success": 0, "scope": "", "started_at": 0.0, "cancelled": False}
_figure_job_lock = threading.Lock()
_figure_cancel = threading.Event()  # 停止标志位


def _run_figure_regen(scope: str) -> None:
    from ..core import courses as courses_core
    from ..core.practice import _FIGURE_KEYWORDS
    from apex_logger import get_logger
    log = get_logger("apex.figure_regen")
    db = get_main_db()
    like = " OR ".join(f"content LIKE '%{kw}%'" for kw in _FIGURE_KEYWORDS)
    where = f"({like})"
    if scope == "missing":
        where += " AND id NOT IN (SELECT question_id FROM question_figures)"
    rows = db.query_all(f"SELECT id, content FROM questions WHERE {where} LIMIT 400")
    with _figure_job_lock:
        _figure_job.update(total=len(rows), done=0, success=0,
                           scope=scope, started_at=time.time(), cancelled=False)
        _figure_cancel.clear()  # 清除之前的停止标志
    log.info("配图批量重生成启动：scope=%s，共 %d 题", scope, len(rows))
    for r in rows:
        # 检查停止信号
        if _figure_cancel.is_set():
            with _figure_job_lock:
                _figure_job["cancelled"] = True
                _figure_job["running"] = False
            log.info("配图重生成被用户取消，已完成 %d/%d 题", _figure_job["done"], _figure_job["total"])
            break
        try:
            ok = courses_core.auto_generate_question_figure(
                db, r["id"], r["content"], force=(scope != "missing"))
        except Exception as exc:  # noqa: BLE001
            log.warning("题 %d 配图重生成失败：%s", r["id"], exc)
            ok = False
        with _figure_job_lock:
            _figure_job["done"] += 1
            if ok:
                _figure_job["success"] += 1
    # 正常完成或被取消后都更新状态
    with _figure_job_lock:
        if not _figure_job.get("cancelled", False):
            _figure_job["running"] = False
            log.info("配图批量重生成完成：成功 %d/%d", _figure_job["success"], _figure_job["total"])


@router.post("/regenerate-figures")
def regenerate_figures(scope: str = "all") -> dict[str, Any]:
    """批量重生成配图（管理员）。scope=all 重生成所有"如图"题；missing 仅补缺图题。

    后台线程执行，立即返回；进度查 GET /regenerate-figures/status。
    需先在设置页配好 API Key 或本地 Ollama，否则强模型算不出规格、只会保留旧图。
    """
    require_admin()
    scope = "missing" if scope == "missing" else "all"
    with _figure_job_lock:
        if _figure_job["running"]:
            raise HTTPException(409, "已有配图重生成任务在运行，请等待完成")
        # 在锁内先占位，防止两个并发 POST 都通过检查、起两个重生成线程
        _figure_job["running"] = True
    threading.Thread(target=_run_figure_regen, args=(scope,),
                     name="apex-figure-regen", daemon=True).start()
    return {"ok": True, "message": f"配图重生成已在后台启动（scope={scope})"}


@router.delete("/regenerate-figures")
def cancel_regenerate_figures() -> dict[str, Any]:
    """取消正在运行的配图重生成任务（管理员）。"""
    require_admin()
    with _figure_job_lock:
        if not _figure_job["running"]:
            raise HTTPException(404, "没有正在运行的配图重生成任务")
        _figure_cancel.set()  # 设置停止信号
    return {"ok": True, "message": "配图重生成任务取消指令已发送，正在安全停止..."}


@router.get("/regenerate-figures/status")
def regenerate_figures_status() -> dict[str, Any]:
    """查询配图重生成进度（管理员）。"""
    require_admin()
    with _figure_job_lock:
        return dict(_figure_job)


# ── AI 补答案（纯题目导入的配套后台任务） ───────────────────────────
# 无答案的题被出题池门禁排除（practice.figure_filter_sql），补全后自动回归。
# 导入入库后自动触发；也可在 qbank 手动启动，随时取消。
_answer_job: dict[str, Any] = {"running": False, "total": 0, "done": 0,
                               "success": 0, "started_at": 0.0, "cancelled": False}
_answer_job_lock = threading.Lock()
_answer_cancel = threading.Event()


def _run_answer_backfill(qids: list[int] | None) -> None:
    from apex_logger import get_logger

    from ..core import answer_gen
    log = get_logger("apex.answer_gen")
    db = get_main_db()
    items = answer_gen.missing_answer_questions(db)
    if qids:
        want = {int(q) for q in qids}
        items = [it for it in items if it["id"] in want]
    with _answer_job_lock:
        _answer_job.update(total=len(items), done=0, success=0,
                           started_at=time.time(), cancelled=False)
        _answer_cancel.clear()
    log.info("AI 补答案启动：共 %d 题", len(items))
    for it in items:
        if _answer_cancel.is_set():
            with _answer_job_lock:
                _answer_job["cancelled"] = True
                _answer_job["running"] = False
            log.info("AI 补答案被取消，已完成 %d/%d", _answer_job["done"], _answer_job["total"])
            return
        try:
            ok = answer_gen.fill_answer(db, it["id"], it["content"],
                                        it["question_type"], it["options"])
        except Exception as exc:  # noqa: BLE001
            log.warning("题 %d AI 补答案失败：%s", it["id"], exc)
            ok = False
        with _answer_job_lock:
            _answer_job["done"] += 1
            if ok:
                _answer_job["success"] += 1
    with _answer_job_lock:
        _answer_job["running"] = False
    log.info("AI 补答案完成：成功 %d/%d", _answer_job["success"], _answer_job["total"])


def _start_answer_backfill(qids: list[int] | None = None) -> bool:
    """启动后台补答案线程；已有任务在跑返回 False。"""
    with _answer_job_lock:
        if _answer_job["running"]:
            return False
        _answer_job["running"] = True  # 锁内占位，防并发双启动
    threading.Thread(target=_run_answer_backfill, args=(qids,),
                     name="apex-answer-backfill", daemon=True).start()
    return True


# ── 知识点自动标注（认知诊断的数据地基）────────────────────────────
# 实测 353 题里 308 题无知识点关联 → 87% 的作答产生不了掌握度更新，
# HO-DINA 诊断没有输入。本任务把 Q 矩阵补齐，并顺带统一混乱的分类命名。
_kp_job: dict[str, Any] = {"running": False, "total": 0, "done": 0,
                           "success": 0, "conflict": 0, "started_at": 0.0,
                           "cancelled": False}
_kp_job_lock = threading.Lock()
_kp_cancel = threading.Event()


def _run_kp_tagging(qids: list[int] | None) -> None:
    from apex_logger import get_logger

    from ..core import kp_tagger
    log = get_logger("apex.kp_tagger")
    db = get_main_db()
    kps, cats = kp_tagger.load_taxonomy(db)
    items = kp_tagger.untagged_questions(db)
    if qids:
        want = {int(q) for q in qids}
        items = [it for it in items if it["id"] in want]
    with _kp_job_lock:
        _kp_job.update(total=len(items), done=0, success=0, conflict=0,
                       started_at=time.time(), cancelled=False)
        _kp_cancel.clear()
    log.info("知识点标注启动：待标注 %d 题，知识点树 %d 个", len(items), len(kps))
    for it in items:
        if _kp_cancel.is_set():
            with _kp_job_lock:
                _kp_job["cancelled"] = True
                _kp_job["running"] = False
            return
        try:
            tagging = kp_tagger.tag_question(it["content"], it["answer"], kps, cats)
            ok = bool(tagging) and kp_tagger.apply_tagging(db, it["id"], tagging)
            conflict = bool(tagging) and tagging.get("verified") == "conflict"
        except Exception as exc:  # noqa: BLE001
            log.warning("题 %d 标注失败：%s", it["id"], exc)
            ok, conflict = False, False
        with _kp_job_lock:
            _kp_job["done"] += 1
            _kp_job["success"] += int(ok)
            _kp_job["conflict"] += int(conflict)
    with _kp_job_lock:
        _kp_job["running"] = False
    log.info("知识点标注完成：成功 %d/%d（冲突待确认 %d）",
             _kp_job["success"], _kp_job["total"], _kp_job["conflict"])


def _start_kp_tagging(qids: list[int] | None = None) -> bool:
    with _kp_job_lock:
        if _kp_job["running"]:
            return False
        _kp_job["running"] = True
    threading.Thread(target=_run_kp_tagging, args=(qids,),
                     name="apex-kp-tagging", daemon=True).start()
    return True


class TagKnowledgeRequest(BaseModel):
    qids: list[int] = Field(default_factory=list)   # 空 = 全部未标注题


@router.post("/tag-knowledge")
def tag_knowledge(req: TagKnowledgeRequest | None = None) -> dict[str, Any]:
    """给未标注知识点的题目自动打标签（管理员）。后台执行。"""
    require_admin()
    if not _start_kp_tagging((req.qids if req else None) or None):
        raise HTTPException(409, "已有知识点标注任务在运行，请等待完成")
    return {"ok": True, "message": "知识点标注已在后台启动"}


@router.delete("/tag-knowledge")
def cancel_tag_knowledge() -> dict[str, Any]:
    require_admin()
    with _kp_job_lock:
        if not _kp_job["running"]:
            raise HTTPException(404, "没有正在运行的标注任务")
        _kp_cancel.set()
    return {"ok": True, "message": "标注任务取消指令已发送"}


@router.get("/tag-knowledge/status")
def tag_knowledge_status() -> dict[str, Any]:
    """标注进度 + 当前未标注题总数（管理员）。"""
    require_admin()
    from ..core.kp_tagger import untagged_count
    with _kp_job_lock:
        out = dict(_kp_job)
    out["untagged"] = untagged_count(get_main_db())
    return out


# ── 批量扩充选择/填空/解答题（题库覆盖度）───────────────────────────
# 实测 105 个规范知识点里 35 个零题、33 个≤2题，选择题全库仅 14 道——
# 模考新高考结构（8单选+3多选）填不满。复用已投产的 ai_generate（含独立
# 复解自洽校验，答案对不上就整批丢弃），对题量不足的知识点批量补题。
_expand_job: dict[str, Any] = {"running": False, "total": 0, "done": 0,
                               "created_total": 0, "failed": 0,
                               "started_at": 0.0, "current": None,
                               "cancelled": False}
_expand_job_lock = threading.Lock()
_expand_cancel = threading.Event()
_EXPAND_MIN_PER_TARGET = 4
_EXPAND_COUNT_PER_CALL = 3


def _expand_targets(db: Database, min_per_target: int) -> list[dict[str, Any]]:
    """题量不足的知识点，最缺的先补；排除伞节点（name==category 的顶层占位）。"""
    rows = db.query_all(
        "SELECT kt.id, kt.name, kt.category, COUNT(DISTINCT qk.question_id) c "
        "FROM knowledge_tags kt "
        "LEFT JOIN question_knowledge qk ON qk.knowledge_id = kt.id "
        "WHERE kt.name != kt.category "
        "GROUP BY kt.id HAVING c < ? ORDER BY c ASC, kt.id ASC",
        (min_per_target,))
    return [{"id": int(r["id"]), "name": r["name"], "category": r["category"],
             "current": int(r["c"])} for r in rows]


def _run_expand(min_per_target: int) -> None:
    from apex_logger import get_logger

    from ..core import ai_generate
    log = get_logger("apex.bulk_expand")
    db = get_main_db()
    todo = _expand_targets(db, min_per_target)
    with _expand_job_lock:
        _expand_job.update(total=len(todo), done=0, created_total=0, failed=0,
                           started_at=time.time(), current=None, cancelled=False)
        _expand_cancel.clear()
    log.info("批量扩充启动：%d 个知识点题量不足 %d", len(todo), min_per_target)
    for t in todo:
        if _expand_cancel.is_set():
            with _expand_job_lock:
                _expand_job["cancelled"] = True
                _expand_job["running"] = False
            log.info("批量扩充被取消，已处理 %d/%d", _expand_job["done"], _expand_job["total"])
            return
        with _expand_job_lock:
            _expand_job["current"] = f"{t['category']}·{t['name']}"
        need = min_per_target - t["current"]
        try:
            result = ai_generate.generate_for_topic(
                db, category=t["category"], sub_category=t["name"],
                count=min(_EXPAND_COUNT_PER_CALL, max(1, need)),
                use_web=False, skip_cooldown=True,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("知识点「%s」批量出题失败：%s", t["name"], exc)
            result = {"ok": False, "created": 0}
        with _expand_job_lock:
            _expand_job["done"] += 1
            _expand_job["created_total"] += result.get("created", 0)
            _expand_job["failed"] += int(not result.get("ok"))
    with _expand_job_lock:
        _expand_job["running"] = False
        _expand_job["current"] = None
    log.info("批量扩充完成：处理 %d 个知识点，新增 %d 题，失败/跳过 %d",
             _expand_job["done"], _expand_job["created_total"], _expand_job["failed"])


def _start_expand(min_per_target: int = _EXPAND_MIN_PER_TARGET) -> bool:
    with _expand_job_lock:
        if _expand_job["running"]:
            return False
        _expand_job["running"] = True
    threading.Thread(target=_run_expand, args=(min_per_target,),
                     name="apex-bulk-expand", daemon=True).start()
    return True


class ExpandQuestionsRequest(BaseModel):
    min_per_target: int = Field(default=_EXPAND_MIN_PER_TARGET, ge=1, le=20)


@router.post("/expand-questions")
def expand_questions(req: ExpandQuestionsRequest | None = None) -> dict[str, Any]:
    """批量扩充选择/填空/解答题，覆盖题量不足的知识点（管理员）。后台执行。

    单次调用真实耗时 10~130+ 秒（免费层 API 排队，波动大），全量跑完可能
    要一两个小时——这是诚实的性能提示，不是"应该很快"的乐观估计。
    """
    require_admin()
    min_per_target = (req.min_per_target if req else None) or _EXPAND_MIN_PER_TARGET
    if not _start_expand(min_per_target):
        raise HTTPException(409, "已有批量出题任务在运行，请等待完成")
    return {"ok": True, "message": "批量出题已在后台启动（预计耗时较长，可随时查看进度）"}


@router.delete("/expand-questions")
def cancel_expand_questions() -> dict[str, Any]:
    require_admin()
    with _expand_job_lock:
        if not _expand_job["running"]:
            raise HTTPException(404, "没有正在运行的批量出题任务")
        _expand_cancel.set()
    return {"ok": True, "message": "批量出题任务取消指令已发送（当前题目做完后停止）"}


@router.get("/expand-questions/status")
def expand_questions_status() -> dict[str, Any]:
    """批量出题进度 + 当前题量不足的知识点数（管理员）。"""
    require_admin()
    with _expand_job_lock:
        out = dict(_expand_job)
    out["pending_targets"] = len(_expand_targets(get_main_db(), _EXPAND_MIN_PER_TARGET))
    return out


class GenerateAnswersRequest(BaseModel):
    qids: list[int] = Field(default_factory=list)   # 空 = 全部缺答案题


@router.post("/generate-answers")
def generate_answers(req: GenerateAnswersRequest | None = None) -> dict[str, Any]:
    """AI 为缺答案的题解题补全（管理员）。后台执行，进度查 GET /generate-answers/status。"""
    require_admin()
    if not _start_answer_backfill((req.qids if req else None) or None):
        raise HTTPException(409, "已有补答案任务在运行，请等待完成")
    return {"ok": True, "message": "AI 补答案已在后台启动"}


@router.delete("/generate-answers")
def cancel_generate_answers() -> dict[str, Any]:
    """取消正在运行的补答案任务（管理员）。"""
    require_admin()
    with _answer_job_lock:
        if not _answer_job["running"]:
            raise HTTPException(404, "没有正在运行的补答案任务")
        _answer_cancel.set()
    return {"ok": True, "message": "补答案任务取消指令已发送"}


@router.get("/generate-answers/status")
def generate_answers_status() -> dict[str, Any]:
    """补答案任务进度 + 当前缺答案题总数（管理员）。"""
    require_admin()
    from ..core.answer_gen import missing_answer_count
    with _answer_job_lock:
        out = dict(_answer_job)
    out["missing"] = missing_answer_count(get_main_db())
    return out
