"""数据库连接管理、初始化、事务、完整性校验与维护。

设计要点：
- 单连接 + ``check_same_thread=False`` + 可重入锁，配合 WAL 模式做到
  多线程读写不互相锁库（满足 apex-jobqueue 的并发需求）。
- 所有写操作通过 :meth:`Database.transaction` 原子化，崩溃不损坏数据。
- ``PRAGMA user_version`` 记录 schema 版本，供 migration 使用。
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from .exceptions import ConnectionError_, IntegrityCheckError, TransactionError

# 当前 schema 版本；新增/修改表结构时递增，并在 migration.py 注册迁移。
# v2：修复遗留库 memory_states.last_review/next_review 的旧 NOT NULL 约束。
# v3：questions 增加题型体系（question_type/options），支持高考单选/多选题。
CURRENT_SCHEMA_VERSION = 3


def _default_db_path() -> Path:
    """获取默认数据库路径：优先读 APEX_DATA_DIR，其次项目内 .apex-data，最后 ~/.apex。"""
    env_dir = os.environ.get("APEX_DATA_DIR")
    if env_dir:
        return Path(env_dir) / "knowledge.db"
    # 检测是否在项目目录内运行
    cwd = Path.cwd()
    if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
        return cwd / ".apex-data" / "knowledge.db"
    return Path.home() / ".apex" / "knowledge.db"


_DEFAULT_DB_PATH = _default_db_path()


def _dict_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    """行工厂：把每一行查询结果统一为 ``dict``（而非 ``sqlite3.Row``）。

    全项目据此统一用字典语义访问列（``row["col"]`` / ``row.get("col")`` /
    ``dict(row)`` / ``"col" in row``），彻底根除 ``sqlite3.Row`` 不支持
    ``.get()`` 而引发的运行期崩溃（错题页 ``'sqlite3.Row' object has no
    attribute 'get'`` 即源于此）。``from_row`` 的 ``dict(row)`` 对二者皆兼容。
    """
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}

# ---- 建表语句 ----------------------------------------------------------------
SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        answer TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        sub_category TEXT NOT NULL DEFAULT '',
        difficulty REAL NOT NULL DEFAULT 0.5,
        source TEXT NOT NULL DEFAULT 'manual',
        parent_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
        is_premium INTEGER NOT NULL DEFAULT 0,
        quality_score REAL NOT NULL DEFAULT 0.0,
        comprehensiveness REAL NOT NULL DEFAULT 0.0,
        is_classic INTEGER NOT NULL DEFAULT 0,
        is_mother_question INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_reviewed_at TEXT,
        review_count INTEGER NOT NULL DEFAULT 0,
        correct_count INTEGER NOT NULL DEFAULT 0,
        question_type TEXT NOT NULL DEFAULT 'fill',
        options TEXT NOT NULL DEFAULT '[]'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS solutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        method_name TEXT NOT NULL,
        method_type TEXT NOT NULL DEFAULT '通用解',
        method_category TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL,
        key_steps TEXT NOT NULL DEFAULT '[]',
        difficulty REAL NOT NULL DEFAULT 0.5,
        is_optimal INTEGER NOT NULL DEFAULT 0,
        computation_load REAL NOT NULL DEFAULT 0.5,
        notes TEXT NOT NULL DEFAULT '',
        order_index INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        parent_id INTEGER REFERENCES knowledge_tags(id) ON DELETE SET NULL,
        importance REAL NOT NULL DEFAULT 0.5,
        question_count INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS question_knowledge (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        knowledge_id INTEGER NOT NULL REFERENCES knowledge_tags(id) ON DELETE CASCADE,
        importance REAL NOT NULL DEFAULT 0.5,
        role TEXT NOT NULL DEFAULT '核心考点',
        UNIQUE(question_id, knowledge_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        to_question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        link_type TEXT NOT NULL,
        strength REAL NOT NULL DEFAULT 0.5,
        description TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        is_auto INTEGER NOT NULL DEFAULT 0,
        UNIQUE(from_question_id, to_question_id, link_type)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        color TEXT NOT NULL DEFAULT '#888888',
        question_count INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS question_tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
        UNIQUE(question_id, tag_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        is_correct INTEGER NOT NULL DEFAULT 0,
        user_answer TEXT NOT NULL DEFAULT '',
        used_solution_id INTEGER REFERENCES solutions(id) ON DELETE SET NULL,
        duration_seconds INTEGER NOT NULL DEFAULT 0,
        review_type TEXT NOT NULL DEFAULT '新学',
        rating TEXT NOT NULL DEFAULT 'good',
        thought_process TEXT NOT NULL DEFAULT '',
        mistake_type TEXT,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memory_states (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL UNIQUE REFERENCES questions(id) ON DELETE CASCADE,
        stability REAL NOT NULL DEFAULT 0.0,
        difficulty REAL NOT NULL DEFAULT 0.0,
        retrievability REAL NOT NULL DEFAULT 0.0,
        repetitions INTEGER NOT NULL DEFAULT 0,
        lapses INTEGER NOT NULL DEFAULT 0,
        last_review TEXT,
        next_review TEXT,
        is_due INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_stats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        total_xp INTEGER NOT NULL DEFAULT 0,
        level INTEGER NOT NULL DEFAULT 1,
        current_streak INTEGER NOT NULL DEFAULT 0,
        longest_streak INTEGER NOT NULL DEFAULT 0,
        total_study_days INTEGER NOT NULL DEFAULT 0,
        total_questions INTEGER NOT NULL DEFAULT 0,
        total_correct INTEGER NOT NULL DEFAULT 0,
        today_xp INTEGER NOT NULL DEFAULT 0,
        today_questions INTEGER NOT NULL DEFAULT 0,
        last_active_date TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS achievements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        icon TEXT NOT NULL DEFAULT '🏆',
        condition_type TEXT NOT NULL DEFAULT 'questions',
        condition_value INTEGER NOT NULL DEFAULT 0,
        xp_reward INTEGER NOT NULL DEFAULT 0,
        rarity TEXT NOT NULL DEFAULT 'common',
        unlocked_at TEXT,
        is_unlocked INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS daily_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL UNIQUE,
        xp_earned INTEGER NOT NULL DEFAULT 0,
        questions_done INTEGER NOT NULL DEFAULT 0,
        review_count INTEGER NOT NULL DEFAULT 0,
        study_duration_seconds INTEGER NOT NULL DEFAULT 0,
        is_goal_achieved INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_type TEXT NOT NULL,
        filename TEXT,
        total_count INTEGER NOT NULL DEFAULT 0,
        success_count INTEGER NOT NULL DEFAULT 0,
        fail_count INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending',
        progress REAL NOT NULL DEFAULT 0.0,
        error_log TEXT,
        result_path TEXT,
        created_at TEXT NOT NULL,
        started_at TEXT,
        completed_at TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS api_usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        model TEXT NOT NULL,
        calls_count INTEGER NOT NULL DEFAULT 0,
        tokens_in INTEGER NOT NULL DEFAULT 0,
        tokens_out INTEGER NOT NULL DEFAULT 0,
        reasoning_tokens INTEGER NOT NULL DEFAULT 0,
        cost_estimate REAL NOT NULL DEFAULT 0.0,
        UNIQUE(date, model)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        review_type TEXT NOT NULL,
        period_start TEXT NOT NULL,
        period_end TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '',
        key_points TEXT NOT NULL DEFAULT '[]',
        new_questions_count INTEGER NOT NULL DEFAULT 0,
        knowledge_coverage TEXT NOT NULL DEFAULT '{}',
        weak_points TEXT NOT NULL DEFAULT '[]',
        progress TEXT NOT NULL DEFAULT '{}',
        methodology TEXT NOT NULL DEFAULT '{}',
        mindmap_path TEXT,
        generated_at TEXT NOT NULL,
        is_auto_generated INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_config (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT NOT NULL UNIQUE,
        value TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    )
    """,
    # ── 公式版本表（三格式存储：LaTeX + MathML + SymPy AST）────
    """
    CREATE TABLE IF NOT EXISTS formula_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        field_name TEXT NOT NULL,
        latex TEXT NOT NULL,
        mathml TEXT,
        sympy_expr TEXT,
        content_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(question_id, field_name, content_hash)
    )
    """,
    # ── 知识图谱知识点表 ──────────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS knowledge_points (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        domain TEXT NOT NULL,
        module TEXT NOT NULL,
        topic TEXT NOT NULL,
        level INTEGER NOT NULL DEFAULT 4,
        parent_id INTEGER REFERENCES knowledge_points(id) ON DELETE SET NULL,
        description TEXT NOT NULL DEFAULT '',
        prerequisites TEXT NOT NULL DEFAULT '[]',
        successors TEXT NOT NULL DEFAULT '[]',
        difficulty_base REAL NOT NULL DEFAULT 0.5,
        exam_weight REAL NOT NULL DEFAULT 0.0,
        core_competencies TEXT NOT NULL DEFAULT '[]',
        common_mistakes TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    )
    """,
    # ── 用户题目状态表（一键跳过/掌握标记）─────────────────────
    """
    CREATE TABLE IF NOT EXISTS user_question_states (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        state TEXT NOT NULL DEFAULT 'normal',
        marked_at TEXT NOT NULL,
        UNIQUE(question_id)
    )
    """,
    # ── 用户知识点掌握状态（BKT）─────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS user_knowledge_states (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        knowledge_point_id INTEGER NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
        p_mastered REAL NOT NULL DEFAULT 0.3,
        p_transit REAL NOT NULL DEFAULT 0.15,
        p_guess REAL NOT NULL DEFAULT 0.1,
        p_slip REAL NOT NULL DEFAULT 0.1,
        total_attempts INTEGER NOT NULL DEFAULT 0,
        correct_attempts INTEGER NOT NULL DEFAULT 0,
        last_updated TEXT NOT NULL,
        UNIQUE(knowledge_point_id)
    )
    """,
    # ── 用户能力值（IRT θ）───────────────────────────────────────
    """
    CREATE TABLE IF NOT EXISTS user_ability (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        theta REAL NOT NULL DEFAULT 0.0,
        total_questions INTEGER NOT NULL DEFAULT 0,
        last_updated TEXT NOT NULL
    )
    """,
)


class Database:
    """SQLite 数据库封装。

    Examples:
        >>> import tempfile, pathlib
        >>> db = Database(pathlib.Path(tempfile.mkdtemp()) / "t.db")
        >>> db.initialize()
        >>> db.table_names()  # doctest: +ELLIPSIS
        [...]
        >>> db.close()
    """

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        wal_mode: bool = True,
        auto_vacuum: bool = True,
    ) -> None:
        """打开（或创建）数据库连接。

        Args:
            db_path: 数据库文件路径，缺省 ``~/.apex/knowledge.db``。传入
                ``":memory:"`` 可用内存库（测试用）。
            wal_mode: 是否启用 WAL 模式（高并发读写不锁库）。
            auto_vacuum: 是否启用自动 vacuum（增量回收碎片）。

        Raises:
            ConnectionError_: 无法打开数据库。
        """
        self.db_path = (
            ":memory:" if db_path == ":memory:" else Path(db_path or _DEFAULT_DB_PATH)
        )
        self._wal_mode = wal_mode
        self._auto_vacuum = auto_vacuum
        self._lock = threading.RLock()
        self._conn = self._connect()

    def _connect(self) -> sqlite3.Connection:
        try:
            if self.db_path != ":memory:":
                assert isinstance(self.db_path, Path)
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                isolation_level=None,  # 由我们手动控制事务
            )
        except sqlite3.Error as exc:
            raise ConnectionError_(
                f"无法打开数据库 {self.db_path}：{exc}。\n"
                f"修复建议：检查路径权限，或确认磁盘空间充足。"
            ) from exc

        conn.row_factory = _dict_factory  # 全项目统一字典语义访问列（修 Row.get 崩溃）
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")  # 写锁竞争时等 5 秒而非直接报错
        conn.execute("PRAGMA journal_size_limit = 10000000")  # WAL 最大 10MB
        if self._auto_vacuum:
            conn.execute("PRAGMA auto_vacuum = INCREMENTAL")
        if self._wal_mode and self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        return conn

    # ---- 事务 ----

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """事务上下文：进入 BEGIN，正常退出 COMMIT，异常 ROLLBACK 并抛出。

        Yields:
            当前连接，可在块内执行多条语句，保证原子性。

        Raises:
            TransactionError: 块内出现数据库错误，已回滚。
        """
        with self._lock:
            try:
                self._conn.execute("BEGIN")
                yield self._conn
                self._conn.execute("COMMIT")
            except Exception as exc:
                self._conn.execute("ROLLBACK")
                if isinstance(exc, sqlite3.Error):
                    raise TransactionError(
                        f"事务执行失败已回滚：{exc}。\n修复建议：检查写入数据是否满足约束。"
                    ) from exc
                raise

    def execute(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> sqlite3.Cursor:
        """执行单条 SQL（自动加锁）。读操作直接用；写操作建议放进 transaction。"""
        with self._lock:
            return self._conn.execute(sql, params)

    def query_one(
        self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()
    ) -> dict[str, Any] | None:
        """执行查询并返回首行字典（或 None）。"""
        cur = self.execute(sql, params)
        return cur.fetchone()

    def query_all(
        self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()
    ) -> list[dict[str, Any]]:
        """执行查询并返回所有行（每行一个字典）。"""
        return self.execute(sql, params).fetchall()

    # ---- 初始化与版本 ----

    def initialize(self) -> None:
        """建表 + 建索引 + 设置 schema 版本。可重复调用（IF NOT EXISTS）。"""
        from .indexes import INDEX_STATEMENTS

        with self.transaction() as conn:
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)
            for stmt in INDEX_STATEMENTS:
                conn.execute(stmt)
        if self.get_user_version() == 0:
            self.set_user_version(CURRENT_SCHEMA_VERSION)

    def get_user_version(self) -> int:
        """读取 ``PRAGMA user_version``（schema 版本号）。"""
        row = self.execute("PRAGMA user_version").fetchone()
        # dict factory 下 PRAGMA 返回 {"user_version": N}，取首个值即版本号。
        return int(next(iter(row.values()))) if row else 0

    def set_user_version(self, version: int) -> None:
        """设置 schema 版本号。"""
        with self._lock:
            self._conn.execute(f"PRAGMA user_version = {int(version)}")

    def table_names(self) -> list[str]:
        """返回所有用户表名（不含 sqlite 内部表）。"""
        rows = self.query_all(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [r["name"] for r in rows]

    # ---- 维护 ----

    def integrity_check(self) -> bool:
        """运行 ``PRAGMA integrity_check``，库完好返回 True。"""
        row = self.execute("PRAGMA integrity_check").fetchone()
        return bool(row) and next(iter(row.values())) == "ok"

    def ensure_integrity(self) -> None:
        """校验完整性，损坏则抛 :class:`IntegrityCheckError`。"""
        if not self.integrity_check():
            raise IntegrityCheckError(
                "数据库完整性校验失败，文件可能已损坏。\n"
                "修复建议：使用 apex_db.repair.repair_database 尝试修复，或从备份恢复。"
            )

    def checkpoint(self) -> None:
        """WAL checkpoint，把 WAL 内容合并回主库，防止 WAL 文件过大。"""
        if self._wal_mode and self.db_path != ":memory:":
            with self._lock:
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def vacuum(self) -> None:
        """整理数据库碎片，回收空间。"""
        with self._lock:
            self._conn.execute("VACUUM")

    def close(self) -> None:
        """关闭连接（关闭前做一次 checkpoint）。"""
        with self._lock:
            try:
                self.checkpoint()
            except sqlite3.Error:
                pass
            self._conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
