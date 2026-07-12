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


def question_pool(db: Database, *, category: str | None = None,
                  keyword: str | None = None, source: str | None = None,
                  limit: int = 50) -> list[dict[str, Any]]:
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
        f"WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?"
    )
    params.append(max(1, min(200, limit)))
    rows = safe_call(lambda: db.query_all(sql, tuple(params)), [])
    return [dict(r) for r in rows]


def _generate_figure_via_ai(content: str, dest_path: Path) -> bool:
    """二级机制：调用本地大模型生成 matplotlib 代码并安全在子进程中渲染。"""
    try:
        from apex_web.core.cockpit import get_airouter
        import subprocess
        import tempfile
        
        router = get_airouter()
        decision = router.decide(3, task_type="generate")
        if not decision.usable:
            return False
        
        prompt = f"""你是一个 Python 数学作图专家，使用 matplotlib 绘图。
请阅读以下高中数学题，并编写 Python 代码绘制其对应的几何、函数或统计图表示意图。

【题目文本】：{content}

【代码硬性约束】：
1. 必须包含 matplotlib 后端声明：
   import matplotlib
   matplotlib.use('Agg')
   import matplotlib.pyplot as plt
   import numpy as np
2. 绝对不能使用 plt.show() 弹窗，否则会导致挂起。
3. 必须设置画布背景色与曲线配色以符合夜间模式：
   - 坐标轴区背景色：ax.set_facecolor('#151823') 或 plt.gca().set_facecolor('#151823')
   - 图表背景色（figure bg）：fig.patch.set_facecolor('#0f1117') 或 plt.gcf().patch.set_facecolor('#0f1117')
   - 几何图形/曲线/线框颜色：优先使用 '#3b8dd8' (蓝色) 或 '#e74c3c' (红色)
   - 标签与标题字体颜色：'#e4e4e7'
   - 网格线颜色：'#2a2d3d'
4. 必须在代码末尾保存图片到指定路径，并正确关闭画布：
   plt.savefig(r"{str(dest_path)}", facecolor='#0f1117', edgecolor='none', dpi=150)
   plt.close()
5. 只输出包裹在 ```python ... ``` 中的代码，不要输出任何额外的解释文本。
"""
        reply, _reasoning = router._complete(  # noqa: SLF001
            decision, prompt,
            system="你是高考数学命题专家，只输出 Python 代码块，不要做任何文本解释。",
            temperature=0.2, timeout=90, use_cache=False,
        )
        m = re.search(r"```python\s*([\s\S]*?)```", reply)
        code = m.group(1).strip() if m else None
        if not code:
            if "import matplotlib" in reply:
                code = reply.strip()
            else:
                return False
                
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as temp_file:
            temp_file.write(code)
            temp_file_path = temp_file.name
            
        try:
            import sys
            res = subprocess.run(
                [sys.executable, temp_file_path],
                timeout=15,
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                _logger.warning("AI 绘图脚本执行失败，代码: %d, stderr: %s", res.returncode, res.stderr)
                return False
            return dest_path.is_file() and dest_path.stat().st_size > 1000
        finally:
            try:
                os.unlink(temp_file_path)
            except OSError:
                pass
    except Exception as e:
        _logger.warning("AI 绘图生成异常: %s", e)
    return False


def auto_generate_question_figure(db: Database, qid: int, content: str) -> bool:
    """自动根据题干及数学模型特征，利用 apex-graphics 生成配图并关联入库。"""
    try:
        from apex_graphics.auto_plot import auto_plot
        from apex_graphics.renderer import save

        # 1) 如果已经有配图，跳过自动生成
        if db.query_one("SELECT filename FROM question_figures WHERE question_id=?", (qid,)):
            return False

        filename = new_video_filename(".png")
        dest = figures_dir() / filename

        # 2) 优先运行本地规则绘图
        result = auto_plot(content)
        if result is not None:
            save(result, dest)
            result.close()
            return set_question_figure(db, qid, filename)

        # 3) 本地规则不匹配 -> 降级为 AI 绘图代码生成沙箱
        if _generate_figure_via_ai(content, dest):
            return set_question_figure(db, qid, filename)
            
        return False
    except Exception as exc:  # noqa: BLE001
        _logger.warning("自动为题 %d 生成配图失败：%s", qid, exc)
        return False

