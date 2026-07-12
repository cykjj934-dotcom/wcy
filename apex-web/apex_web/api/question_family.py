"""题目管理 API：题目 CRUD、母题树、配图、文档解析导入（管理员）。

v5 移除了同步阻塞的 AI 改题端点（/{qid}/ai-variants）：
现场生成逐题阻塞几十秒，不适合请求路径；变式需求走本地 apex-variant 规则生成。
自动画图（matplotlib 启发式）因符号标注不可靠已弃用——配图由管理员人工上传。
"""
from __future__ import annotations

import asyncio
from typing import Any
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
async def create_question(req: QuestionUpsertRequest) -> dict[str, Any]:
    """新增题目（管理员）。选择题需带 options 与字母答案。"""
    require_admin()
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
    from ..core.courses import auto_generate_question_figure
    auto_generate_question_figure(get_main_db(), qid, fields["content"])
    return {"ok": True, "id": qid}


@router.patch("/{qid}")
async def update_question(qid: int, req: QuestionUpsertRequest) -> dict[str, Any]:
    """编辑题目（管理员）：题干/答案/分类/难度/题型/选项。"""
    require_admin()
    from apex_db.crud import questions as questions_crud

    db = get_main_db()
    if not db.query_one("SELECT id FROM questions WHERE id=?", (qid,)):
        raise HTTPException(404, "题目不存在")
    fields = _validate_upsert(req, require_content=False)
    questions_crud.update(db, qid, **fields)
    return {"ok": True}


@router.delete("/{qid}")
async def delete_question(qid: int) -> dict[str, Any]:
    """删除题目（管理员）。子题一并删除；试卷引用一并摘除。"""
    require_admin()
    db = get_main_db()
    if not db.query_one("SELECT id FROM questions WHERE id=?", (qid,)):
        raise HTTPException(404, "题目不存在")
    with db.transaction() as conn:
        conn.execute("DELETE FROM exam_paper_questions WHERE question_id=?", (qid,))
        conn.execute("DELETE FROM questions WHERE parent_id=?", (qid,))
        conn.execute("DELETE FROM questions WHERE id=?", (qid,))
    return {"ok": True}


@router.get("/{qid}/detail")
async def question_detail(qid: int) -> dict[str, Any]:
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
async def serve_figure(qid: int):
    from fastapi.responses import FileResponse
    from ..core import courses as content
    filename = content.get_question_figure(get_main_db(), qid)
    if not filename:
        raise HTTPException(404, "该题无配图")
    p = content.figure_path(filename)
    if p is None or not p.is_file():
        raise HTTPException(404, "配图文件不存在")
    return FileResponse(p, media_type=content.FIGURE_MIME.get(p.suffix.lower(), "image/png"),
                        headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/{qid}/figure")
async def remove_figure(qid: int) -> dict[str, Any]:
    require_admin()
    from ..core import courses as content
    if not content.delete_question_figure(get_main_db(), qid):
        raise HTTPException(404, "该题无配图")
    return {"ok": True}



@router.post("/import/parse")
async def import_parse(
    file: UploadFile | None = File(default=None),
    text: str = Form(default=""),
    use_ai: bool = Form(default=True),
) -> dict[str, Any]:
    """上传文档（txt/md/docx/pdf）或粘贴文本 → 解析出题目预览列表（不入库）。"""
    require_admin()
    from apex_web.core.doc_import import MAX_UPLOAD_BYTES, extract_text, parse_document

    raw_text = (text or "").strip()
    if file is not None and file.filename:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        await file.close()
        try:
            raw_text = extract_text(file.filename, data)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
    if not raw_text:
        raise HTTPException(422, "请上传文件或粘贴文本")
    # 规则解析瞬时；AI 增强走本地推理可能要几十秒——放线程池不卡事件循环
    return await asyncio.to_thread(parse_document, raw_text, use_ai=use_ai)


class ImportCommitRequest(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    paper: dict[str, Any] | None = None   # 非空时同时组成档案卷 {title, year, paper_type}


@router.post("/import/commit")
async def import_commit(req: ImportCommitRequest) -> dict[str, Any]:
    """把预览确认后的题目入库（可选同时组成档案卷）。"""
    require_admin()
    from apex_web.core.doc_import import commit_import

    if not req.items:
        raise HTTPException(422, "没有可入库的题目")
    return commit_import(get_main_db(), req.items, paper=req.paper)


@router.get("/missing-figures")
async def missing_figures() -> list[dict[str, Any]]:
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
async def get_family_tree() -> list[dict[str, Any]]:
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

    return result
