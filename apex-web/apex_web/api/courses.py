"""课程 API：自建视频课上传/播放/课后练习。

设计要点：
  * 上传走 multipart 流式落盘（8MB 分块），不整段进内存；超限即中止并清理半成品
  * 播放端点手写 HTTP Range 支持（206 Partial Content），保证 <video> 拖动进度条可用
  * 视频文件名是服务端生成的 uuid，客户端无法用路径参数触达 videos 目录以外的文件
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from apex_logger import get_logger

from ..core import courses as core
from .auth import require_admin, require_login
from .context import get_db, get_main_db

_logger = get_logger("apex.api.courses")

router = APIRouter(prefix="/courses", tags=["courses"])

_CHUNK = 8 * 1024 * 1024  # 8MB


class CommentCreate(BaseModel):
    content: str


class CourseCreate(BaseModel):
    title: str
    description: str = ""
    category: str = ""


class CourseUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    category: str | None = None


class LessonRename(BaseModel):
    title: str


class LessonQuestions(BaseModel):
    question_ids: list[int]


class ProgressUpdate(BaseModel):
    position_seconds: float = 0
    duration_seconds: float = 0
    completed: bool | None = None


# ── 课程 ─────────────────────────────────────────────────────────


@router.get("/")
def courses_index() -> dict[str, Any]:
    return core.list_courses(get_db())


@router.post("/")
def create_course(req: CourseCreate) -> dict[str, Any]:
    require_admin()
    title = req.title.strip()
    if not title:
        raise HTTPException(422, "课程标题不能为空")
    cid = core.create_course(get_main_db(), title, req.description, req.category)
    return {"ok": True, "id": cid}


# ── 选题池（必须定义在 /{course_id} 之前，否则 "question-pool" 会被当成课程 id）──


@router.get("/question-pool")
@router.get("/question-pool/")
def get_question_pool(
    category: str | None = None,
    keyword: str | None = None,
    source: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    return core.question_pool(get_db(), category=category, keyword=keyword,
                              source=source, limit=limit, offset=offset)


@router.get("/question-pool/count")
def get_question_pool_count(
    category: str | None = None,
    keyword: str | None = None,
    source: str | None = None,
) -> dict[str, Any]:
    """当前筛选下的题目总数。题库管理此前只取前 40 条且没有翻页控件——
    348 道题里有 308 道浏览不到，只能靠猜关键词搜。"""
    return {"ok": True, "total": core.question_pool_count(
        get_db(), category=category, keyword=keyword, source=source)}


@router.get("/{course_id:int}")
def get_course(course_id: int) -> dict[str, Any]:
    detail = core.course_detail(get_db(), course_id)
    if detail is None:
        raise HTTPException(404, "课程不存在")
    return detail


@router.patch("/{course_id:int}")
def patch_course(course_id: int, req: CourseUpdate) -> dict[str, Any]:
    require_admin()
    ok = core.update_course(get_main_db(), course_id, title=req.title,
                            description=req.description, category=req.category)
    if not ok:
        raise HTTPException(404, "课程不存在")
    return {"ok": True}


@router.delete("/{course_id:int}")
def remove_course(course_id: int) -> dict[str, Any]:
    """删除课程（管理员）。

    路径类型约束 `:int`（而非纯 `{course_id}`）：与 question_family.py 的
    `/{qid:int}` 同一防御——避免后续注册的具名路由被这里的单段通配符先
    抢先匹配、把路径字面量当 course_id 转 int 失败而 422。已实测确认
    question_family.py 里同样模式导致过 4 个"停止任务"按钮悄悄失效。"""
    require_admin()
    if not core.delete_course(get_main_db(), course_id):
        raise HTTPException(404, "课程不存在")
    return {"ok": True}


# ── 课时上传 ──────────────────────────────────────────────────────


@router.post("/{course_id}/lessons")
async def upload_lesson(course_id: int, title: str = Form(""), video: UploadFile = File(...)) -> dict[str, Any]:
    """上传一节课的视频（仅管理员）。multipart 表单：title + video 文件。"""
    require_admin()
    db = get_main_db()
    if not db.query_one("SELECT id FROM courses WHERE id=?", (course_id,)):
        raise HTTPException(404, "课程不存在")

    ext = core.safe_video_ext(video.filename or "")
    if ext is None:
        raise HTTPException(422, "仅支持 mp4 / m4v / webm / mov 格式的视频")

    filename = core.new_video_filename(ext)
    dest = core.videos_dir() / filename
    size = 0
    try:
        with open(dest, "wb") as fh:
            while True:
                chunk = await video.read(_CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > core.MAX_VIDEO_BYTES:
                    raise HTTPException(413, "视频超过 4GB 上限")
                fh.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        _logger.error("视频落盘失败: %s", exc)
        raise HTTPException(500, "视频保存失败，请重试")
    finally:
        await video.close()

    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(422, "视频文件为空")

    lesson_title = title.strip() or os.path.splitext(video.filename or "")[0] or "未命名课时"
    lesson_id = core.create_lesson(db, course_id, lesson_title, filename, size)
    if lesson_id is None:
        dest.unlink(missing_ok=True)
        raise HTTPException(404, "课程不存在")
    return {"ok": True, "lesson_id": lesson_id, "size": size}


# ── 课时管理 ──────────────────────────────────────────────────────


@router.patch("/lessons/{lesson_id}")
def rename_lesson(lesson_id: int, req: LessonRename) -> dict[str, Any]:
    require_admin()
    if not req.title.strip():
        raise HTTPException(422, "标题不能为空")
    if not core.rename_lesson(get_main_db(), lesson_id, req.title):
        raise HTTPException(404, "课时不存在")
    return {"ok": True}


@router.delete("/lessons/{lesson_id}")
def remove_lesson(lesson_id: int) -> dict[str, Any]:
    require_admin()
    if not core.delete_lesson(get_main_db(), lesson_id):
        raise HTTPException(404, "课时不存在")
    return {"ok": True}


@router.put("/lessons/{lesson_id}/questions")
def set_questions(lesson_id: int, req: LessonQuestions) -> dict[str, Any]:
    require_admin()
    count = core.set_lesson_questions(get_main_db(), lesson_id, req.question_ids)
    if count < 0:
        raise HTTPException(404, "课时不存在")
    return {"ok": True, "count": count}


# ── 留言区（全员可发；本人或管理员可删）──────────────────────────


@router.get("/lessons/{lesson_id}/comments")
def get_comments(lesson_id: int) -> list[dict[str, Any]]:
    return core.list_comments(get_main_db(), lesson_id)


@router.post("/lessons/{lesson_id}/comments")
def post_comment(lesson_id: int, req: CommentCreate) -> dict[str, Any]:
    user = require_login()
    cid = core.add_comment(get_main_db(), lesson_id, int(user["id"]), user["username"], req.content)
    if cid is None:
        raise HTTPException(422, "留言内容为空、超过 500 字或课时不存在")
    return {"ok": True, "id": cid}


@router.delete("/comments/{comment_id}")
def remove_comment(comment_id: int) -> dict[str, Any]:
    user = require_login()
    ok = core.delete_comment(get_main_db(), comment_id,
                             user_id=int(user["id"]), is_admin=user.get("role") == "admin")
    if not ok:
        raise HTTPException(403, "只能删除自己的留言")
    return {"ok": True}


# ── 本堂课笔记（管理员上传；全员可看）────────────────────────────


@router.post("/lessons/{lesson_id}/notes")
async def upload_note(lesson_id: int, file: UploadFile = File(...)) -> dict[str, Any]:
    require_admin()
    db = get_main_db()
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        raise HTTPException(404, "课时不存在")
    ext = core.safe_note_ext(file.filename or "")
    if ext is None:
        raise HTTPException(422, "笔记仅支持图片（png/jpg/webp/gif）或 PDF")
    filename = core.new_video_filename(ext)  # uuid 命名规则复用
    dest = core.notes_dir() / filename
    size = 0
    try:
        with open(dest, "wb") as fh:
            while True:
                chunk = await file.read(_CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > core.MAX_NOTE_BYTES:
                    raise HTTPException(413, "笔记文件超过 50MB 上限")
                fh.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        _logger.error("笔记落盘失败: %s", exc)
        raise HTTPException(500, "笔记保存失败，请重试")
    finally:
        await file.close()
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(422, "文件为空")
    note_id = core.create_note(db, lesson_id, filename, file.filename or "", size)
    return {"ok": True, "note_id": note_id}


@router.get("/lessons/{lesson_id}/notes")
def get_notes(lesson_id: int) -> list[dict[str, Any]]:
    return core.list_notes(get_main_db(), lesson_id)


@router.get("/notes/{note_id}/file")
def serve_note(note_id: int):
    from fastapi.responses import FileResponse
    note = core.get_note(get_main_db(), note_id)
    if note is None:
        raise HTTPException(404, "笔记不存在")
    p = core.note_path(note["filename"])
    if p is None or not p.is_file():
        raise HTTPException(404, "笔记文件不存在")
    media = core.NOTE_MIME.get(p.suffix.lower(), "application/octet-stream")
    return FileResponse(p, media_type=media,
                        headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/notes/{note_id}")
def remove_note(note_id: int) -> dict[str, Any]:
    require_admin()
    if not core.delete_note(get_main_db(), note_id):
        raise HTTPException(404, "笔记不存在")
    return {"ok": True}


@router.post("/lessons/{lesson_id}/notes/{note_id}/generate-homework")
def generate_homework(lesson_id: int, note_id: int) -> dict[str, Any]:
    """从这份课堂笔记 OCR 识别 + AI 出题，自动挂到本课时作业（管理员）。

    不需要再手动打开选题器逐题挑——识别出的题直接入库并追加挂载
    （不影响已手动选好的题）。同步阻塞调用（OCR + AI 结构化可能耗时
    10~60+ 秒），走线程池（def）；前端已把这条路径加入长超时白名单。
    """
    require_admin()
    db = get_main_db()
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        raise HTTPException(404, "课时不存在")
    result = core.generate_homework_from_note(db, lesson_id, note_id)
    if not result["ok"] and not result.get("created"):
        raise HTTPException(422, result.get("reason") or "识别失败")
    return result


@router.get("/lessons/{lesson_id}/questions")
def get_questions(lesson_id: int) -> list[dict[str, Any]]:
    return core.lesson_questions(get_db(), lesson_id)


@router.post("/lessons/{lesson_id}/progress")
def save_progress(lesson_id: int, req: ProgressUpdate) -> dict[str, Any]:
    ok = core.save_progress(get_db(), lesson_id, req.position_seconds,
                            req.duration_seconds, req.completed)
    if not ok:
        raise HTTPException(404, "课时不存在")
    return {"ok": True}


# ── 视频流（HTTP Range）──────────────────────────────────────────


def _iter_file(path, start: int, end: int):
    """按块产出 [start, end] 闭区间的文件内容。"""
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = fh.read(min(_CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/lessons/{lesson_id}/video")
def stream_video(lesson_id: int, request: Request):
    """视频流端点：支持 Range 请求，<video> 才能拖动进度条/断点续播。"""
    lesson = core.get_lesson(get_db(), lesson_id)
    if lesson is None:
        raise HTTPException(404, "课时不存在")
    path = core.video_path(lesson["video_file"])
    if path is None or not path.is_file():
        raise HTTPException(404, "视频文件不存在")

    file_size = path.stat().st_size
    ext = path.suffix.lower()
    media_type = core.VIDEO_MIME.get(ext, "application/octet-stream")
    common_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, max-age=3600",
    }

    range_header = request.headers.get("range", "")
    if range_header.startswith("bytes="):
        try:
            spec = range_header.removeprefix("bytes=").split(",")[0].strip()
            start_s, _, end_s = spec.partition("-")
            if start_s:
                start = int(start_s)
                end = int(end_s) if end_s else file_size - 1
            else:
                # 后缀范围：bytes=-N（最后 N 字节）
                suffix = int(end_s)
                start = max(0, file_size - suffix)
                end = file_size - 1
        except ValueError:
            raise HTTPException(400, "Range 头格式错误")
        if start >= file_size or start < 0 or end < start:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
        end = min(end, file_size - 1)
        return StreamingResponse(
            _iter_file(path, start, end),
            status_code=206,
            media_type=media_type,
            headers={
                **common_headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(end - start + 1),
            },
        )

    return StreamingResponse(
        _iter_file(path, 0, file_size - 1),
        media_type=media_type,
        headers={**common_headers, "Content-Length": str(file_size)},
    )
