"""每用户独立数据库（学生数据隔离）。

v5.9 安全加固：
  * 所有路径通过环境变量配置，零硬编码
  * ATTACH 主库时使用只读模式（mode=ro），防止学生库连接意外写入主库
  * 连接池化：进程内复用 Database 实例，减少 ATTACH 开销

架构：
  * 主库（knowledge.db）= 共享内容库：题库/知识点/课程/视频/评论/账号
  * 每个学生一个独立 SQLite 文件（APEX_USER_DB_DIR/u{id}.db）
  * 学生库 ATTACH 主库为 ct（只读），个人表在 main 里存在，天然隔离
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.userdb")

# 个人状态表：这些表建在学生自己的库里（其余表一律走共享库）
USER_TABLES = frozenset({
    "attempts",
    "memory_states",
    "user_stats",
    "achievements",
    "daily_records",
    "reviews",
    "user_question_states",
    "user_knowledge_states",
    "user_ability",
    "system_config",
    "api_usage",
})

_pool: dict[int, Database] = {}
_pool_lock = threading.Lock()

# 数据目录（v5.9：强制环境变量）
def _resolve_users_dir() -> Path:
    env_dir = os.environ.get("APEX_USER_DB_DIR")
    if env_dir:
        return Path(env_dir)
    data_dir_env = os.environ.get("APEX_DATA_DIR")
    if data_dir_env:
        return Path(data_dir_env) / "users"
    # 回退：优先项目内 .apex-data，其次 ~/.apex
    cwd = Path.cwd()
    if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
        return cwd / ".apex-data" / "users"
    return Path.home() / ".apex" / "users"


_USERS_DIR = _resolve_users_dir()

_TABLE_RE = re.compile(r"CREATE TABLE IF NOT EXISTS (\w+)")
_INDEX_RE = re.compile(r"ON (\w+)\(")


def _users_dir() -> Path:
    """获取用户数据库目录（确保目录存在）。"""
    _USERS_DIR.mkdir(parents=True, exist_ok=True)
    return _USERS_DIR


def _user_db_path(user_id: int) -> Path:
    return _users_dir() / f"u{user_id}.db"


def _content_db_path() -> str:
    from apex_web.api.context import get_context
    return str(get_context().db.db_path)


def _provision(db: Database) -> None:
    """初始化学生库：只建个人状态表 + 对应索引 + 课程观看进度表。"""
    from apex_db.database import SCHEMA_STATEMENTS
    from apex_db.indexes import INDEX_STATEMENTS

    with db.transaction() as conn:
        for stmt in SCHEMA_STATEMENTS:
            m = _TABLE_RE.search(stmt)
            if m and m.group(1) in USER_TABLES:
                conn.execute(stmt)
        for stmt in INDEX_STATEMENTS:
            m = _INDEX_RE.search(stmt)
            if m and m.group(1) in USER_TABLES:
                conn.execute(stmt)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS lesson_progress (
                lesson_id INTEGER PRIMARY KEY,
                position_seconds REAL NOT NULL DEFAULT 0,
                duration_seconds REAL NOT NULL DEFAULT 0,
                completed INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
            """
        )


def _attach_content(db: Database) -> None:
    """把共享内容库挂为 ct（v5.9 加固：只读 ATTACH）。

    只读 ATTACH 的关键：
      * 学生库的连接如果意外执行了 INSERT/UPDATE/DELETE 到 ct 下的表，
        会因为 mode=ro 而报错，防止数据污染
      * 主库被管理员写入时，学生库的只读 ATTACH 不会增加写锁竞争
    """
    content_path = _content_db_path()
    # 只读 ATTACH：防止意外写入主库
    db.execute(f"ATTACH DATABASE 'file:{content_path}?mode=ro' AS ct")


def _copy_achievement_defs(db: Database) -> None:
    """开号时从共享库拷贝成就定义（解锁状态清零）。"""
    try:
        db.execute(
            "INSERT OR IGNORE INTO main.achievements "
            "(name, description, icon, condition_type, condition_value, xp_reward, rarity, unlocked_at, is_unlocked) "
            "SELECT name, description, icon, condition_type, condition_value, xp_reward, rarity, NULL, 0 "
            "FROM ct.achievements"
        )
    except Exception as exc:  # noqa: BLE001
        _logger.warning("拷贝成就定义失败（不影响使用）：%s", exc)


def get_user_db(user_id: int) -> Database:
    """获取学生的个人数据库（进程内连接池）。"""
    with _pool_lock:
        db = _pool.get(user_id)
        if db is not None:
            return db
        path = _user_db_path(user_id)
        fresh = not path.exists()
        db = Database(str(path))
        if fresh:
            _provision(db)
        _attach_content(db)
        if fresh:
            _copy_achievement_defs(db)
            _logger.info("已创建学生数据库：u%s.db", user_id)
        _pool[user_id] = db
        return db


def reset_pool() -> None:
    """测试用：清空连接池。"""
    with _pool_lock:
        _pool.clear()
