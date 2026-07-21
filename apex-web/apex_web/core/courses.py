"""课程模块核心逻辑：自建视频课 + 课后练习。

产品形态（v5.1 新增板块）：
  * 用户自己上传课程视频（本地存储在 APEX_DATA_DIR/videos/，无任何外部服务）
  * 每节课可从题库挑选若干道题挂为「课后练习」，做题走既有判题/XP/FSRS/错题本管线
  * 单用户软件：观看进度按 lesson 维度记录，不建用户维度

表结构为增量新建（CREATE TABLE IF NOT EXISTS，老库自动升级），不动既有 schema。
SQLite 默认不开外键级联，删除时在代码里显式级联。
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from apex_db import Database
from apex_logger import get_logger

from .util import safe_call

_logger = get_logger("apex.courses")

# 允许的视频格式（浏览器可直接播放的容器；mov 是 macOS 录屏默认格式）
ALLOWED_VIDEO_EXTS = {".mp4", ".m4v", ".webm", ".mov"}
VIDEO_MIME = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
}
# 单个视频体积上限（字节）。4GB 足够容纳 2 小时 1080p 课程录屏。
MAX_VIDEO_BYTES = 4 * 1024 * 1024 * 1024

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS lessons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        video_file TEXT NOT NULL,
        video_size INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS lesson_questions (
        lesson_id INTEGER NOT NULL,
        question_id INTEGER NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (lesson_id, question_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS lesson_progress (
        lesson_id INTEGER PRIMARY KEY,
        position_seconds REAL NOT NULL DEFAULT 0,
        duration_seconds REAL NOT NULL DEFAULT 0,
        completed INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL
    )
    """,
    # 留言区（全员可发，管理员可删任意）
    """
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        username TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    # 本堂课笔记（管理员上传的图片/PDF）
    """
    CREATE TABLE IF NOT EXISTS lesson_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id INTEGER NOT NULL,
        filename TEXT NOT NULL,
        orig_name TEXT NOT NULL DEFAULT '',
        size INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    # 题目人工配图（替代不可靠的自动画图）
    """
    CREATE TABLE IF NOT EXISTS question_figures (
        question_id INTEGER PRIMARY KEY,
        filename TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    # 真题档案：整卷实体（历年真题/模拟卷/管理员自组卷）。共享内容，仅管理员增删。
    """
    CREATE TABLE IF NOT EXISTS exam_papers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        year INTEGER NOT NULL DEFAULT 0,
        region TEXT NOT NULL DEFAULT '',
        paper_type TEXT NOT NULL DEFAULT '真题',
        duration_minutes INTEGER NOT NULL DEFAULT 120,
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    # 试卷-题目关联（含分节/序号/分值），删除试卷时代码里显式级联
    """
    CREATE TABLE IF NOT EXISTS exam_paper_questions (
        paper_id INTEGER NOT NULL,
        question_id INTEGER NOT NULL,
        section TEXT NOT NULL DEFAULT '',
        seq INTEGER NOT NULL DEFAULT 0,
        score REAL NOT NULL DEFAULT 5,
        PRIMARY KEY (paper_id, question_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_paper_questions ON exam_paper_questions(paper_id, seq)",
    "CREATE INDEX IF NOT EXISTS idx_lessons_course ON lessons(course_id, position)",
    "CREATE INDEX IF NOT EXISTS idx_comments_lesson ON comments(lesson_id, id)",
    "CREATE INDEX IF NOT EXISTS idx_lesson_notes ON lesson_notes(lesson_id, id)",
]

_schema_ready = False


def ensure_content_schema(db: Database) -> None:
    """在【主库/内容库】幂等建表；进程内只执行一次。

    ⚠️ 只能传主库（get_main_db()）——在学生连接上执行 CREATE TABLE 会把内容表
    建进学生个人库 main，遮蔽 ATTACH 的共享表，学生将看不到任何课程。
    lesson_progress 在这里建的是管理员本人的；学生的由 userdb._provision 建在个人库。

    apex-db 连接是 isolation_level=None（自动提交）；多语句用 db.transaction()，
    事务块内必须用 conn（Lock 不可重入）。
    """
    global _schema_ready
    if _schema_ready:
        return
    # 防御性迁移：早期开发版的同名表结构不同（无关键列），检测到即重建。
    # 这些表只在 v5.1 开发期出现过、从未有生产数据，直接重建是安全的。
    _signature = {"comments": "username", "lesson_notes": "filename", "question_figures": "filename"}
    stale: list[str] = []
    for table, col in _signature.items():
        cols = {r["name"] for r in db.query_all(f"PRAGMA table_info({table})")}
        if cols and col not in cols:
            stale.append(table)
    with db.transaction() as conn:
        for table in stale:
            _logger.warning("检测到旧版 %s 表结构，重建", table)
            conn.execute(f"DROP TABLE IF EXISTS {table}")
        for sql in _SCHEMA:
            conn.execute(sql)
    _schema_ready = True


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def videos_dir() -> Path:
    """视频落盘目录：APEX_DATA_DIR/videos/。"""
    from apex_web.api.context import get_config
    root = Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "videos"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_video_ext(filename: str) -> str | None:
    """返回合法的小写扩展名；不允许的格式返回 None。"""
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if ext in ALLOWED_VIDEO_EXTS else None


def new_video_filename(ext: str) -> str:
    """生成不可预测的落盘文件名（uuid），避免用户文件名带来的路径/编码问题。"""
    return f"{uuid.uuid4().hex}{ext}"


def video_path(video_file: str) -> Path | None:
    """由 DB 中的文件名解析绝对路径，并确保仍在 videos 目录内。"""
    if not video_file or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]{2,5}", video_file):
        return None
    p = (videos_dir() / video_file).resolve()
    if not p.is_relative_to(videos_dir().resolve()):
        return None
    return p


# ── 课程 CRUD ─────────────────────────────────────────────────────


def create_course(db: Database, title: str, description: str = "", category: str = "") -> int:
    cur = db.execute(
        "INSERT INTO courses (title, description, category, created_at) VALUES (?,?,?,?)",
        (title.strip(), description.strip(), category.strip(), _now()),
    )
    return int(cur.lastrowid)


def update_course(db: Database, course_id: int, *, title: str | None = None,
                  description: str | None = None, category: str | None = None) -> bool:
    row = db.query_one("SELECT id FROM courses WHERE id=?", (course_id,))
    if not row:
        return False
    if title is not None and title.strip():
        db.execute("UPDATE courses SET title=? WHERE id=?", (title.strip(), course_id))
    if description is not None:
        db.execute("UPDATE courses SET description=? WHERE id=?", (description.strip(), course_id))
    if category is not None:
        db.execute("UPDATE courses SET category=? WHERE id=?", (category.strip(), course_id))
    return True


def delete_course(db: Database, course_id: int) -> bool:
    """删除课程：级联删除课时/挂题/进度（原子），随后清理视频文件。"""
    lessons = db.query_all("SELECT id, video_file FROM lessons WHERE course_id=?", (course_id,))
    with db.transaction() as conn:
        for les in lessons:
            conn.execute("DELETE FROM lesson_questions WHERE lesson_id=?", (les["id"],))
            conn.execute("DELETE FROM lesson_progress WHERE lesson_id=?", (les["id"],))
        conn.execute("DELETE FROM lessons WHERE course_id=?", (course_id,))
        cur = conn.execute("DELETE FROM courses WHERE id=?", (course_id,))
        deleted = cur.rowcount > 0
    if deleted:
        for les in lessons:
            _delete_video_file(les["video_file"])
    return deleted


def list_courses(db: Database) -> dict[str, Any]:
    """课程列表 + 「继续上课」信息（最近观看且未看完的课时）。"""
    rows = safe_call(lambda: db.query_all(
        "SELECT c.id, c.title, c.description, c.category, c.created_at, "
        "COUNT(l.id) AS lesson_count, "
        "COALESCE(SUM(CASE WHEN lp.completed=1 THEN 1 ELSE 0 END), 0) AS done_count "
        "FROM courses c "
        "LEFT JOIN lessons l ON l.course_id = c.id "
        "LEFT JOIN lesson_progress lp ON lp.lesson_id = l.id "
        "GROUP BY c.id ORDER BY c.id DESC"
    ), [])
    courses = [dict(r) for r in rows]

    cont = safe_call(lambda: db.query_one(
        "SELECT l.id AS lesson_id, l.title AS lesson_title, l.course_id, "
        "c.title AS course_title, lp.position_seconds, lp.duration_seconds "
        "FROM lesson_progress lp "
        "JOIN lessons l ON l.id = lp.lesson_id "
        "JOIN courses c ON c.id = l.course_id "
        "WHERE lp.completed = 0 AND lp.position_seconds > 5 "
        "ORDER BY lp.updated_at DESC LIMIT 1"
    ), None)
    return {"courses": courses, "continue": dict(cont) if cont else None}


def course_detail(db: Database, course_id: int) -> dict[str, Any] | None:
    course = db.query_one("SELECT * FROM courses WHERE id=?", (course_id,))
    if not course:
        return None
    lessons = db.query_all(
        "SELECT l.id, l.title, l.position, l.video_size, l.created_at, "
        "COALESCE(lp.position_seconds, 0) AS position_seconds, "
        "COALESCE(lp.duration_seconds, 0) AS duration_seconds, "
        "COALESCE(lp.completed, 0) AS completed, "
        "(SELECT COUNT(*) FROM lesson_questions lq WHERE lq.lesson_id = l.id) AS question_count "
        "FROM lessons l LEFT JOIN lesson_progress lp ON lp.lesson_id = l.id "
        "WHERE l.course_id=? ORDER BY l.position, l.id",
        (course_id,),
    )
    return {**dict(course), "lessons": [dict(r) for r in lessons]}


# ── 课时 ─────────────────────────────────────────────────────────


def create_lesson(db: Database, course_id: int, title: str, video_file: str, video_size: int) -> int | None:
    if not db.query_one("SELECT id FROM courses WHERE id=?", (course_id,)):
        return None
    pos_row = db.query_one(
        "SELECT COALESCE(MAX(position), 0) + 1 AS p FROM lessons WHERE course_id=?", (course_id,))
    cur = db.execute(
        "INSERT INTO lessons (course_id, title, position, video_file, video_size, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (course_id, title.strip() or "未命名课时", int(pos_row["p"]), video_file, video_size, _now()),
    )
    return int(cur.lastrowid)


def get_lesson(db: Database, lesson_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM lessons WHERE id=?", (lesson_id,))
    return dict(row) if row else None


def rename_lesson(db: Database, lesson_id: int, title: str) -> bool:
    cur = db.execute("UPDATE lessons SET title=? WHERE id=?", (title.strip(), lesson_id))
    return cur.rowcount > 0


def delete_lesson(db: Database, lesson_id: int) -> bool:
    row = db.query_one("SELECT video_file FROM lessons WHERE id=?", (lesson_id,))
    if not row:
        return False
    with db.transaction() as conn:
        conn.execute("DELETE FROM lesson_questions WHERE lesson_id=?", (lesson_id,))
        conn.execute("DELETE FROM lesson_progress WHERE lesson_id=?", (lesson_id,))
        conn.execute("DELETE FROM lessons WHERE id=?", (lesson_id,))
    _delete_video_file(row["video_file"])
    return True


def _delete_video_file(video_file: str) -> None:
    p = video_path(video_file)
    try:
        if p and p.is_file():
            p.unlink()
    except OSError as exc:
        _logger.warning("删除视频文件失败 %s: %s", video_file, exc)


# ── 课后练习挂题 ──────────────────────────────────────────────────


def set_lesson_questions(db: Database, lesson_id: int, question_ids: list[int]) -> int:
    """整体替换某课时挂载的题目（保持给定顺序），返回实际挂载数量。"""
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        return -1
    # 先在事务外校验题目存在性（事务块内不能再调 db.query_one，Lock 不可重入）
    valid: list[int] = []
    seen: set[int] = set()
    for qid in question_ids:
        try:
            qid = int(qid)
        except (TypeError, ValueError):
            continue
        if qid in seen:
            continue
        if db.query_one("SELECT id FROM questions WHERE id=?", (qid,)):
            valid.append(qid)
            seen.add(qid)
    with db.transaction() as conn:
        conn.execute("DELETE FROM lesson_questions WHERE lesson_id=?", (lesson_id,))
        for pos, qid in enumerate(valid):
            conn.execute(
                "INSERT INTO lesson_questions (lesson_id, question_id, position) VALUES (?,?,?)",
                (lesson_id, qid, pos),
            )
    return len(valid)


def add_lesson_questions(db: Database, lesson_id: int, question_ids: list[int]) -> int:
    """把题目追加挂到某课时（保留已有的，接在后面）——不同于 set_lesson_questions
    的整体替换：AI 从笔记自动出题场景下，教师可能已经手动选了几道题，
    再次生成不该把手动选的挤掉。已挂过的题跳过（不重复挂），返回新增数量。
    """
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        return -1
    existing = {int(r["question_id"]) for r in db.query_all(
        "SELECT question_id FROM lesson_questions WHERE lesson_id=?", (lesson_id,))}
    start_pos = db.query_one(
        "SELECT COALESCE(MAX(position), -1) AS m FROM lesson_questions WHERE lesson_id=?",
        (lesson_id,))["m"] + 1
    to_add: list[int] = []
    for qid in question_ids:
        try:
            qid = int(qid)
        except (TypeError, ValueError):
            continue
        if qid in existing or qid in to_add:
            continue
        if db.query_one("SELECT id FROM questions WHERE id=?", (qid,)):
            to_add.append(qid)
    with db.transaction() as conn:
        for i, qid in enumerate(to_add):
            conn.execute(
                "INSERT INTO lesson_questions (lesson_id, question_id, position) VALUES (?,?,?)",
                (lesson_id, qid, start_pos + i),
            )
    return len(to_add)


def generate_homework_from_note(db: Database, lesson_id: int, note_id: int) -> dict[str, Any]:
    """从课堂笔记（图片/PDF）自动 OCR + 出题 + 挂载为该课时作业。

    产品诉求：老师上传笔记后不必再手动打开选题器逐题挑选——笔记里的题目
    直接识别出来，入库后自动挂到这堂课的课后练习。复用 doc_import 现成
    管线（OCR/规则切题/AI 结构化增强/自洽查重全都有），不重新发明一遍。

    返回 {ok, created, attached, ids, reason?}。同步阻塞调用（OCR+出题
    可能耗时 10~60+ 秒），调用方（API 层）应放线程池，前端要走长超时白名单。
    """
    from . import doc_import

    note = get_note(db, note_id)
    if not note or int(note["lesson_id"]) != int(lesson_id):
        return {"ok": False, "created": 0, "attached": 0, "ids": [], "reason": "笔记不存在"}
    path = note_path(note["filename"])
    if not path or not path.is_file():
        return {"ok": False, "created": 0, "attached": 0, "ids": [], "reason": "笔记文件缺失"}

    try:
        text = doc_import.extract_text_with_vision_fallback(note["orig_name"], path.read_bytes())
    except ValueError as exc:
        return {"ok": False, "created": 0, "attached": 0, "ids": [], "reason": str(exc)}

    parsed = doc_import.parse_document(text, use_ai=True)
    items = parsed.get("items") or []
    if not items:
        return {"ok": False, "created": 0, "attached": 0, "ids": [],
                "reason": parsed.get("reason") or "笔记里没识别出题目"}

    result = doc_import.commit_import(db, items, source="lesson_note")
    created_ids = result.get("question_ids") or []
    attached = add_lesson_questions(db, lesson_id, created_ids) if created_ids else 0
    return {
        "ok": bool(created_ids), "created": len(created_ids), "attached": max(attached, 0),
        "ids": created_ids, "skipped": result.get("skipped", 0),
        "answers_pending": result.get("answers_pending", 0),
        "reason": result.get("reason") if not created_ids else None,
    }


def lesson_questions(db: Database, lesson_id: int) -> list[dict[str, Any]]:
    """课后练习题卡数据（按挂载顺序，精确取题不做母题→子题解析）。"""
    from apex_db.crud import questions as questions_crud
    from apex_web.core.practice import _question_card_data

    rows = db.query_all(
        "SELECT question_id FROM lesson_questions WHERE lesson_id=? ORDER BY position",
        (lesson_id,),
    )
    cards = []
    for r in rows:
        q = safe_call(lambda qid=r["question_id"]: questions_crud.get(db, qid), None)
        card = _question_card_data(q, db) if q else None
        if card:
            cards.append(card)
    return cards


# ── 观看进度 ─────────────────────────────────────────────────────


def save_progress(db: Database, lesson_id: int, position_seconds: float,
                  duration_seconds: float, completed: bool | None = None) -> bool:
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        return False
    # 看到 90% 以上自动算完成；显式传 completed 优先
    if completed is None:
        completed = duration_seconds > 0 and position_seconds >= duration_seconds * 0.9
    db.execute(
        "INSERT INTO lesson_progress (lesson_id, position_seconds, duration_seconds, completed, updated_at) "
        "VALUES (?,?,?,?,?) "
        "ON CONFLICT(lesson_id) DO UPDATE SET "
        "position_seconds=excluded.position_seconds, "
        "duration_seconds=excluded.duration_seconds, "
        # 已完成状态不因回看被降级
        "completed=MAX(lesson_progress.completed, excluded.completed), "
        "updated_at=excluded.updated_at",
        (lesson_id, float(position_seconds), float(duration_seconds), int(bool(completed)), _now()),
    )
    return True


# ── 留言区 ────────────────────────────────────────────────────────


def list_comments(db: Database, lesson_id: int, limit: int = 200) -> list[dict[str, Any]]:
    rows = safe_call(lambda: db.query_all(
        "SELECT id, lesson_id, user_id, username, content, created_at "
        "FROM comments WHERE lesson_id=? ORDER BY id DESC LIMIT ?",
        (lesson_id, max(1, min(500, limit))),
    ), [])
    return [dict(r) for r in rows]


def add_comment(db: Database, lesson_id: int, user_id: int, username: str, content: str) -> int | None:
    content = (content or "").strip()
    if not content or len(content) > 500:
        return None
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        return None
    cur = db.execute(
        "INSERT INTO comments (lesson_id, user_id, username, content, created_at) VALUES (?,?,?,?,?)",
        (lesson_id, user_id, username, content, _now()),
    )
    return int(cur.lastrowid)


def delete_comment(db: Database, comment_id: int, *, user_id: int, is_admin: bool) -> bool:
    """删除留言：本人或管理员。"""
    row = db.query_one("SELECT user_id FROM comments WHERE id=?", (comment_id,))
    if not row:
        return False
    if not is_admin and int(row["user_id"]) != int(user_id):
        return False
    db.execute("DELETE FROM comments WHERE id=?", (comment_id,))
    return True


# ── 本堂课笔记（管理员上传图片/PDF，全员可看） ─────────────────────

ALLOWED_NOTE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf"}
NOTE_MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".pdf": "application/pdf",
}
MAX_NOTE_BYTES = 50 * 1024 * 1024  # 单个笔记文件 50MB


def notes_dir() -> Path:
    from apex_web.api.context import get_config
    root = Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "lesson_notes"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_note_ext(filename: str) -> str | None:
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if ext in ALLOWED_NOTE_EXTS else None


def note_path(filename: str) -> Path | None:
    if not filename or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]{2,5}", filename):
        return None
    p = (notes_dir() / filename).resolve()
    if not p.is_relative_to(notes_dir().resolve()):
        return None
    return p


def create_note(db: Database, lesson_id: int, filename: str, orig_name: str, size: int) -> int | None:
    if not db.query_one("SELECT id FROM lessons WHERE id=?", (lesson_id,)):
        return None
    cur = db.execute(
        "INSERT INTO lesson_notes (lesson_id, filename, orig_name, size, created_at) VALUES (?,?,?,?,?)",
        (lesson_id, filename, orig_name[:120], size, _now()),
    )
    return int(cur.lastrowid)


def list_notes(db: Database, lesson_id: int) -> list[dict[str, Any]]:
    rows = safe_call(lambda: db.query_all(
        "SELECT id, lesson_id, filename, orig_name, size, created_at "
        "FROM lesson_notes WHERE lesson_id=? ORDER BY id",
        (lesson_id,),
    ), [])
    out = []
    for r in rows:
        d = dict(r)
        d["is_pdf"] = d["filename"].endswith(".pdf")
        out.append(d)
    return out


def get_note(db: Database, note_id: int) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM lesson_notes WHERE id=?", (note_id,))
    return dict(row) if row else None


def delete_note(db: Database, note_id: int) -> bool:
    row = db.query_one("SELECT filename FROM lesson_notes WHERE id=?", (note_id,))
    if not row:
        return False
    db.execute("DELETE FROM lesson_notes WHERE id=?", (note_id,))
    p = note_path(row["filename"])
    try:
        if p and p.is_file():
            p.unlink()
    except OSError as exc:
        _logger.warning("删除笔记文件失败 %s: %s", row["filename"], exc)
    return True


# ── 题目人工配图（管理员上传，替代不可靠的自动画图） ────────────────

ALLOWED_FIGURE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
FIGURE_MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".svg": "image/svg+xml",
}
MAX_FIGURE_BYTES = 10 * 1024 * 1024


def figures_dir() -> Path:
    from apex_web.api.context import get_config
    root = Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "figures"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_figure_ext(filename: str) -> str | None:
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if ext in ALLOWED_FIGURE_EXTS else None


def figure_path(filename: str) -> Path | None:
    if not filename or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]{2,5}", filename):
        return None
    p = (figures_dir() / filename).resolve()
    if not p.is_relative_to(figures_dir().resolve()):
        return None
    return p


def set_question_figure(db: Database, question_id: int, filename: str) -> bool:
    if not db.query_one("SELECT id FROM questions WHERE id=?", (question_id,)):
        return False
    old = db.query_one("SELECT filename FROM question_figures WHERE question_id=?", (question_id,))
    db.execute(
        "INSERT INTO question_figures (question_id, filename, created_at) VALUES (?,?,?) "
        "ON CONFLICT(question_id) DO UPDATE SET filename=excluded.filename, created_at=excluded.created_at",
        (question_id, filename, _now()),
    )
    if old and old["filename"] != filename:
        p = figure_path(old["filename"])
        try:
            if p and p.is_file():
                p.unlink()
        except OSError:
            pass
    return True


def get_question_figure(db: Database, question_id: int) -> str | None:
    row = db.query_one("SELECT filename FROM question_figures WHERE question_id=?", (question_id,))
    return row["filename"] if row else None


def delete_question_figure(db: Database, question_id: int) -> bool:
    row = db.query_one("SELECT filename FROM question_figures WHERE question_id=?", (question_id,))
    if not row:
        return False
    db.execute("DELETE FROM question_figures WHERE question_id=?", (question_id,))
    p = figure_path(row["filename"])
    try:
        if p and p.is_file():
            p.unlink()
    except OSError:
        pass
    return True


# ── 选题池（供前端挑题弹窗浏览题库） ───────────────────────────────


def _pool_filters(category: str | None, keyword: str | None,
                  source: str | None) -> tuple[list[str], list[Any]]:
    """选题池的筛选条件。列表查询与计数共用，避免两处口径漂移。"""
    clauses = ["parent_id IS NULL"]
    params: list[Any] = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if keyword:
        clauses.append("(content LIKE ? OR sub_category LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if source:
        clauses.append("source = ?")
        params.append(source)
    return clauses, params


def question_pool_count(db: Database, *, category: str | None = None,
                        keyword: str | None = None,
                        source: str | None = None) -> int:
    """当前筛选下的题目总数——题库管理要显示"共 N 题、第 x/y 页"。"""
    clauses, params = _pool_filters(category, keyword, source)
    row = safe_call(lambda: db.query_one(
        f"SELECT COUNT(*) AS n FROM questions WHERE {' AND '.join(clauses)}",
        tuple(params)), None)
    return int(row["n"]) if row else 0


def question_pool(db: Database, *, category: str | None = None,
                  keyword: str | None = None, source: str | None = None,
                  limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    clauses = ["parent_id IS NULL"]
    params: list[Any] = []
    if category:
        clauses.append("category = ?")
        params.append(category)
    if keyword:
        clauses.append("(content LIKE ? OR sub_category LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if source:
        clauses.append("source = ?")
        params.append(source)
    sql = (
        "SELECT id, content, category, sub_category, difficulty, question_type FROM questions "
        f"WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ? OFFSET ?"
    )
    params.append(max(1, min(200, limit)))
    params.append(max(0, int(offset)))
    rows = safe_call(lambda: db.query_all(sql, tuple(params)), [])
    return [dict(r) for r in rows]


def _generate_figure_via_spec(content: str, dest_path: Path, *, allow_ai: bool = True) -> bool:
    """二级机制：强模型把题目条件算成【结构化坐标规格】，由 spec_plot 确定性渲染真题级配图。

    取代旧的"让模型自由写 matplotlib 代码"方案——那要模型同时懂几何、算坐标、写对代码，
    弱模型必出烂图（点错位/丢条件/通用示意图），且子进程执行模型代码本身有安全隐患。
    现在模型只负责算坐标（经严格校验，坏规格丢弃），绘制交给受控渲染器保证质量。

    v5.9.1 视觉质检闭环：渲染后用视觉模型（glm-4v-flash 免费）对照题意审图，
    发现"图形种类不符/构造点错位/直角标错"等问题时，把问题清单拼回提示词重算一版。
    视觉不可用时自动跳过质检（行为等同旧版）；两版都不过则采用带反馈修正的最新版
    （弱审校模型可能误杀，宁可落图并记日志，也不让"如图"题大面积无图）。
    """
    try:
        from apex_web.core.figure_spec import generate_figure_spec, review_figure, validate_spec
        from apex_web.core.solid_spec import solve_solid_spec
        from apex_graphics.spec_plot import plot_spec
        from apex_graphics.renderer import save, to_png

        # ── 快路径：标准立体几何直接闭式求解，不动模型 ──────────────
        # 实测本题库 148 道「如图」题 100% 命中这条路径。让模型去猜坐标既贵
        # 又不准：一次配图最坏 4 次规格调用 + 2 次视觉审图，且生产实测模型会
        # 把「PA=PB=PC、O 为中心」的顶点放到 A 正上方（自称的直角点积算出
        # 1.75）。闭式解零 token、零误差、瞬时完成，同类题画风还统一。
        det = solve_solid_spec(content)
        if det is not None and validate_spec(det) is not None:
            fig = plot_spec(det)
            try:
                save(fig, dest_path, transparent=True)
            finally:
                fig.close()
            if dest_path.is_file() and dest_path.stat().st_size > 500:
                _logger.info("配图由确定性求解器生成（未调用模型）")
                return True
            # 落盘失败才继续走模型路径

        # allow_ai=False（文档导入的同步入库路径）：快路径解不了就到此为止。
        # 模型规格 + 视觉质检一题最坏要几分钟，会把入库请求拖到前端超时；
        # 缺图题入库后照常出现在「缺图题」清单，由批量重生成任务后台补。
        if not allow_ai:
            return False

        final_spec = None
        critique: str | None = None
        for attempt in (1, 2):
            spec = generate_figure_spec(content, critique=critique)
            if spec is None:
                break  # 第 1 轮：无图可画；第 2 轮：重算失败则沿用上一版
            final_spec = spec
            fig = plot_spec(spec)
            try:
                png = to_png(fig, dpi=160)
            finally:
                fig.close()
            review = review_figure(content, png)
            if review is None or review.get("pass", True):
                break
            critique = "；".join(review.get("problems") or [])[:400]
            if not critique:
                break
            _logger.info("配图质检未通过（%s），带反馈重画", critique)

        if final_spec is None:
            return False
        fig = plot_spec(final_spec)
        try:
            # 透明背景：深色底不再烤进 SVG，前端亮/暗主题与打印页都能用
            save(fig, dest_path, transparent=True)
        finally:
            fig.close()
        return dest_path.is_file() and dest_path.stat().st_size > 500
    except Exception as exc:  # noqa: BLE001
        _logger.warning("结构化配图生成异常：%s", exc)
        return False


def auto_generate_question_figure(db: Database, qid: int, content: str, *, force: bool = False,
                                  allow_ai: bool = True) -> bool:
    """自动根据题干及数学模型特征，利用 apex-graphics 生成配图并关联入库。

    仅对"如图/见图/图中"等**确实引用了配图**的题生成配图——普通题目一律不配图。
    这是所有配图生成路径（启动补图/导入/AI 出题/变式/批量重生成）的统一门禁：用户明确
    要求"不是所有题都必须给图像"，且能省下免费 API 的宝贵并发额度。

    force=True：即使已有配图也重生成（**安全替换**——新图生成成功后才由 set_question_figure
    upsert 覆盖并删旧文件；生成失败则保留旧图不动，绝不把题变成无图）。用于批量刷新存量烂图。
    """
    from .practice import needs_figure

    if not needs_figure(content):
        return False
    try:
        from apex_graphics.auto_plot import auto_plot
        from apex_graphics.renderer import save

        # 已有配图且非强制 → 跳过
        if not force and db.query_one("SELECT filename FROM question_figures WHERE question_id=?", (qid,)):
            return False

        # 子题（变式）与母题共享配图：母题有图则不再为子题单独生成（省 AI 调用；
        # 读取侧 serve_figure / attach_figure_fields 均已回落母题图）
        row = db.query_one("SELECT parent_id FROM questions WHERE id=?", (qid,))
        parent_id = row.get("parent_id") if row else None
        if parent_id and db.query_one(
            "SELECT filename FROM question_figures WHERE question_id=?", (int(parent_id),)
        ):
            return False

        filename = new_video_filename(".svg")
        dest = figures_dir() / filename
        # 1) 优先本地规则绘图（解析几何/函数/统计，忠实且矢量；透明背景适配双主题）
        result = auto_plot(content)
        if result is not None:
            save(result, dest, transparent=True)
            result.close()
            return set_question_figure(db, qid, filename)

        # 2) 规则不匹配 -> 强模型算结构化坐标规格 -> 确定性渲染（真题级）
        # allow_ai=False 时只允许零成本路径（auto_plot / solid_spec 闭式求解）
        if _generate_figure_via_spec(content, dest, allow_ai=allow_ai):
            return set_question_figure(db, qid, filename)

        # 生成失败：清掉可能的空文件，保留旧图（force 模式下不使题变无图）
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    except Exception as exc:  # noqa: BLE001
        _logger.warning("自动为题 %d 生成配图失败：%s", qid, exc)
        return False

