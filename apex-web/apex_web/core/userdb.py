"""每用户独立数据库（学生数据隔离）。

架构：
  * 主库（现有 knowledge.db）= 共享内容库：题库/知识点/课程/视频/评论/账号，
    同时也是管理员本人的个人库（管理员即软件所有者，历史数据原地保留）。
  * 每个学生一个独立 SQLite 文件（APEX_DATA_DIR/users/u{id}.db），
    只建"个人状态表"（做题记录/FSRS/XP/掌握度/设置…），
    并 ATTACH 主库为 ct——SQLite 未限定表名按 main → attached 顺序解析，
    学生库里没有 questions/courses 等内容表，查询自然落到共享库；
    个人表在 main 里存在，天然隔离。既有单用户业务代码零改动。

  这样 attempts JOIN questions 等跨库查询直接可用（SQLite 支持跨库 JOIN），
  评论等社区数据未限定名解析到 ct 落入共享库，所有人可见。
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.userdb")

# 个人状态表：这些表建在学生自己的库里（其余表一律走共享库）
USER_TABLES = frozenset({
    "attempts",            # 做题记录
    "memory_states",       # FSRS 记忆状态
    "user_stats",          # XP/等级/连胜
    "achievements",        # 成就（定义+解锁状态混存，开号时从共享库拷贝定义）
    "daily_records",       # 每日记录
    "reviews",             # 复习配置/好题典藏标记
    "user_question_states",
    "user_knowledge_states",  # BKT 掌握度
    "user_ability",        # IRT 能力值
    "system_config",       # 个人设置（主题/XP目标/密码锁）
    "api_usage",
})

_pool: dict[int, Database] = {}
_pool_lock = threading.Lock()


def _users_dir() -> Path:
    from apex_web.api.context import get_config
    d = Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "users"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _user_db_path(user_id: int) -> Path:
    return _users_dir() / f"u{user_id}.db"


def _content_db_path() -> str:
    from apex_web.api.context import get_context
    return str(get_context().db.db_path)


_TABLE_RE = re.compile(r"CREATE TABLE IF NOT EXISTS (\w+)")
_INDEX_RE = re.compile(r"ON (\w+)\(")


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
        # 课程观看进度（个人）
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
    """把共享内容库挂为 ct（每个连接都要执行一次）。"""
    db.execute("ATTACH DATABASE ? AS ct", (_content_db_path(),))
    db.execute("PRAGMA busy_timeout = 5000")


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
    """测试用：清空连接池（Database 无显式 close，交给 GC 断开连接）。"""
    with _pool_lock:
        _pool.clear()
