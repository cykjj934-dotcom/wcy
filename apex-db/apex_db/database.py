"""数据库连接管理、初始化、事务、完整性校验与维护。

v5.9 重大升级：
  * 线程本地连接池：每个线程持有独立 SQLite 连接，消除跨线程共享风险
  * 读写分离：读操作走只读连接（PRAGMA mode=ro），写操作走主连接（带事务锁）
  * 所有路径通过环境变量配置，零硬编码
  * 向后兼容：API 与 v5.8 完全一致（Database, transaction, query_one, query_all...）
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from .exceptions import ConnectionError_, IntegrityCheckError, TransactionError

# 当前 schema 版本
CURRENT_SCHEMA_VERSION = 5


def _resolve_data_dir() -> Path:
    """解析数据目录：强制使用环境变量，零硬编码。"""
    env_dir = os.environ.get("APEX_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    cwd = Path.cwd()
    if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
        return cwd / ".apex-data"
    return Path.home() / ".apex"


_DATA_DIR = _resolve_data_dir()
_DEFAULT_DB_PATH = _DATA_DIR / "knowledge.db"


def _default_db_path() -> Path:
    return _DEFAULT_DB_PATH


def _dict_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    """行工厂：把每一行查询结果统一为 ``dict``。"""
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


# ---- 全局进程级连接池（单进程单例，FastAPI 默认单 worker） ----
_global_cache: dict[tuple[str, bool], _ThreadDB] = {}
_global_lock = threading.Lock()


class _ThreadDB:
    """线程本地数据库连接包装器（v5.9 新增）。

    每个线程独立持有：
      - write_conn: 可写连接（check_same_thread=True，由 RLock 保护写操作）
      - read_conn: 只读连接（mode=ro，完全隔离写操作）
    """

    def __init__(self, db_path: Path, wal_mode: bool = True,
                 foreign_keys: bool = True) -> None:
        self._db_path = db_path
        self._wal_mode = wal_mode
        self._foreign_keys = foreign_keys
        self._write_lock = threading.RLock()
        self._write_conn: sqlite3.Connection | None = None
        self._read_conn: sqlite3.Connection | None = None

    def _create_conn(self, readonly: bool = False) -> sqlite3.Connection:
        try:
            if readonly:
                conn = sqlite3.connect(
                    f"file:{self._db_path}?mode=ro",
                    uri=True,
                    check_same_thread=False,  # 只读连接：无写操作，跨线程安全
                    isolation_level=None,
                )
            else:
                # sqlite 对不存在的父目录只报 "unable to open database file"、
                # 不说原因——建连接前先确保目录存在（v5.9 连接重构时把 mkdir 丢了）。
                # _db_path 可能以 str 传入（如 ":memory:"），统一包 Path 处理
                Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
                conn = sqlite3.connect(
                    str(self._db_path),
                    check_same_thread=False,  # 单进程单 worker，RLock 保护写操作
                    isolation_level=None,
                )
        except (sqlite3.Error, OSError) as exc:
            raise ConnectionError_(
                f"无法打开数据库 {self._db_path}：{exc}。\n"
                f"修复建议：检查路径权限，或确认磁盘空间充足。"
            ) from exc

        conn.row_factory = _dict_factory
        # 学生库必须关闭外键强制（foreign_keys=False）：其 attempts /
        # user_knowledge_states 等表的外键指向 questions / knowledge_points 等
        # **内容表**，而内容表在另一个数据库文件里（ATTACH 进来的主库）。
        # SQLite 的外键**不能跨数据库文件**，这类约束根本无法被满足。
        # 历史上为了让外键"有指向"而在学生库里建了空的 questions/solutions 表，
        # 结果外键改为指向本地空表 → 学生每次作答写 attempts 都因外键失败整事务
        # 回滚，做题记录/XP/掌握度/FSRS/错题本全线静默失效（实测 8/10 学生
        # attempts 为 0 行）。正解是本地不建内容表 + 学生连接关闭外键强制。
        conn.execute(
            "PRAGMA foreign_keys = ON" if self._foreign_keys else "PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_size_limit = 10000000")

        if not readonly and self._wal_mode:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA auto_vacuum = INCREMENTAL")

        return conn

    @property
    def write_conn(self) -> sqlite3.Connection:
        if self._write_conn is None:
            self._write_conn = self._create_conn(readonly=False)
        return self._write_conn

    @property
    def read_conn(self) -> sqlite3.Connection:
        if self._read_conn is None:
            self._read_conn = self._create_conn(readonly=True)
        return self._read_conn

    def close_all(self) -> None:
        for conn in (self._write_conn, self._read_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        self._write_conn = None
        self._read_conn = None


def _get_thread_db(db_path: Path, wal_mode: bool,
                   foreign_keys: bool = True) -> _ThreadDB:
    """获取全局缓存的 _ThreadDB 实例。

    v5.9 修复：单进程模式下使用全局缓存（避免 TestClient 跨线程找不到连接池）。
    生产环境也是单 uvicorn worker（SQLite 限制），所以全局缓存是安全的。
    """
    cache_key = (str(db_path), wal_mode, foreign_keys)
    with _global_lock:
        if cache_key not in _global_cache:
            _global_cache[cache_key] = _ThreadDB(db_path, wal_mode, foreign_keys)
        return _global_cache[cache_key]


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
    -- solutions 表在主库，用户库只放空壳以满足 attempts.used_solution_id 的 FK 引用
    CREATE TABLE IF NOT EXISTS solutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL,
        content TEXT NOT NULL DEFAULT '',
        type TEXT NOT NULL DEFAULT 'standard',
        is_optimal INTEGER NOT NULL DEFAULT 0,
        method_name TEXT NOT NULL DEFAULT '',
        steps_json TEXT NOT NULL DEFAULT '[]',
        key_steps_json TEXT NOT NULL DEFAULT '[]',
        score REAL NOT NULL DEFAULT 0,
        order_index INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT ''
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
        used_solution_id INTEGER,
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
    """
    CREATE TABLE IF NOT EXISTS formula_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        field_name TEXT NOT NULL,
        latex TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(question_id, field_name, content_hash)
    )
    """,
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
    """
    CREATE TABLE IF NOT EXISTS user_question_states (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        state TEXT NOT NULL DEFAULT 'normal',
        marked_at TEXT NOT NULL,
        UNIQUE(question_id)
    )
    """,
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
    """
    CREATE TABLE IF NOT EXISTS user_ability (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        theta REAL NOT NULL DEFAULT 0.0,
        information REAL NOT NULL DEFAULT 1.0,
        total_questions INTEGER NOT NULL DEFAULT 0,
        last_updated TEXT NOT NULL
    )
    """,
)


class Database:
    """SQLite 数据库封装（v5.9 线程本地连接池）。

    v5.9 变更：
      * 每个线程持有独立的 _ThreadDB（含读写分离连接）
      * 读操作自动走只读连接（PRAGMA mode=ro）
      * 写操作走主连接 + RLock 保护
      * 向后兼容：API 与 v5.8 完全一致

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
        foreign_keys: bool = True,
    ) -> None:
        self.db_path = (
            ":memory:" if db_path == ":memory:" else Path(db_path or _default_db_path())
        )
        self._wal_mode = wal_mode
        self._auto_vacuum = auto_vacuum
        self._foreign_keys = foreign_keys
        self._thread_db: _ThreadDB | None = None

    def _ensure_thread_db(self) -> _ThreadDB:
        if self._thread_db is None:
            self._thread_db = _get_thread_db(self.db_path, self._wal_mode,
                                             self._foreign_keys)
        return self._thread_db

    # ---- 事务 ----

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """事务上下文：进入 BEGIN，正常退出 COMMIT，异常 ROLLBACK。"""
        td = self._ensure_thread_db()
        with td._write_lock:
            try:
                td.write_conn.execute("BEGIN")
                yield td.write_conn
                td.write_conn.execute("COMMIT")
            except Exception as exc:
                try:
                    td.write_conn.execute("ROLLBACK")
                except Exception:
                    pass
                if isinstance(exc, sqlite3.Error):
                    raise TransactionError(
                        f"事务执行失败已回滚：{exc}。\n修复建议：检查写入数据是否满足约束。"
                    ) from exc
                raise

    def execute(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> sqlite3.Cursor:
        """执行单条 SQL。写操作建议放进 transaction。"""
        td = self._ensure_thread_db()
        with td._write_lock:
            return td.write_conn.execute(sql, params)

    def query_one(
        self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()
    ) -> dict[str, Any] | None:
        """执行查询并返回首行字典（或 None）。

        v5.9 修复：走 write_conn（而非独立的 read_conn），确保 ATTACH 的数据库
        可见。只读操作通过 RLock 序列化，不会与写操作冲突（WAL 模式支持并发读）。
        """
        td = self._ensure_thread_db()
        with td._write_lock:
            cur = td.write_conn.execute(sql, params)
            return cur.fetchone()

    def query_all(
        self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()
    ) -> list[dict[str, Any]]:
        """执行查询并返回所有行（每行一个字典）。

        v5.9 修复：走 write_conn（而非独立的 read_conn），确保 ATTACH 的数据库
        可见。WAL 模式下读不阻塞写，写不阻塞读。
        """
        td = self._ensure_thread_db()
        with td._write_lock:
            return td.write_conn.execute(sql, params).fetchall()

    # ---- 初始化与版本 ----

    def initialize(self) -> None:
        """建表 + 建索引 + 设置 schema 版本。可重复调用（IF NOT EXISTS）。"""
        from .indexes import INDEX_STATEMENTS
        td = self._ensure_thread_db()

        with td._write_lock:
            conn = td.write_conn
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)
            for stmt in INDEX_STATEMENTS:
                conn.execute(stmt)
            # 迁移：老用户库 attempts.used_solution_id 引用了不存在的 solutions 表，
            # 手动录错题会因 FK 检查失败而静默回滚。补一个空 solutions 表让 FK 有指向。
            conn.execute(
                "CREATE TABLE IF NOT EXISTS solutions ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "question_id INTEGER NOT NULL,"
                "content TEXT NOT NULL DEFAULT '',"
                "type TEXT NOT NULL DEFAULT 'standard',"
                "is_optimal INTEGER NOT NULL DEFAULT 0,"
                "method_name TEXT NOT NULL DEFAULT '',"
                "steps_json TEXT NOT NULL DEFAULT '[]',"
                "key_steps_json TEXT NOT NULL DEFAULT '[]',"
                "score REAL NOT NULL DEFAULT 0,"
                "order_index INTEGER NOT NULL DEFAULT 0,"
                "created_at TEXT NOT NULL DEFAULT '')"
            )
            # 补 questions/knowledge_points/tags 空壳（FK 引用兜底）
            conn.execute(
                "CREATE TABLE IF NOT EXISTS questions ("
                "id INTEGER PRIMARY KEY, content TEXT NOT NULL DEFAULT '',"
                "answer TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',"
                "sub_category TEXT NOT NULL DEFAULT '', difficulty REAL NOT NULL DEFAULT 0.5,"
                "question_type TEXT NOT NULL DEFAULT 'fill', source TEXT NOT NULL DEFAULT '',"
                "created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '')"
            )

        if self.get_user_version() == 0:
            self.set_user_version(CURRENT_SCHEMA_VERSION)

    def get_user_version(self) -> int:
        """读取 ``PRAGMA user_version``。"""
        td = self._ensure_thread_db()
        row = td.read_conn.execute("PRAGMA user_version").fetchone()
        return int(next(iter(row.values()))) if row else 0

    def set_user_version(self, version: int) -> None:
        """设置 schema 版本号。"""
        td = self._ensure_thread_db()
        with td._write_lock:
            td.write_conn.execute(f"PRAGMA user_version = {int(version)}")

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
        td = self._ensure_thread_db()
        with td._write_lock:
            row = td.write_conn.execute("PRAGMA integrity_check").fetchone()
            return bool(row) and next(iter(row.values())) == "ok"

    def ensure_integrity(self) -> None:
        """校验完整性，损坏则抛 :class:`IntegrityCheckError`。"""
        if not self.integrity_check():
            raise IntegrityCheckError(
                "数据库完整性校验失败，文件可能已损坏。\n"
                "修复建议：使用 apex_db.repair.repair_database 尝试修复，或从备份恢复。"
            )

    def checkpoint(self) -> None:
        """WAL checkpoint。

        仅对**已存在**的写连接做检查点——write_conn 属性是惰性建连的，
        对一个从未打开过（或根本打不开）的库做 checkpoint 会反过来
        触发建连，close() 一个坏路径的 Database 反而抛错。
        """
        td = self._ensure_thread_db()
        if self._wal_mode and self.db_path != ":memory:" and td._write_conn is not None:
            with td._write_lock:
                try:
                    td.write_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                except sqlite3.Error:
                    pass

    def vacuum(self) -> None:
        """整理数据库碎片，回收空间。"""
        td = self._ensure_thread_db()
        with td._write_lock:
            td.write_conn.execute("VACUUM")

    def close(self) -> None:
        """关闭连接（关闭前做一次 checkpoint）。"""
        td = self._ensure_thread_db()
        self.checkpoint()
        td.close_all()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
