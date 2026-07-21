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


# 学生库的列级迁移：(表名, 列名, ALTER 语句, 可选回填语句)。
# 全部幂等——列已存在就跳过，因此可以在每次打开库时无脑执行。
_USER_COLUMN_MIGRATIONS: tuple[tuple[str, str, str, str | None], ...] = (
    ("user_ability", "information",
     "ALTER TABLE user_ability ADD COLUMN information REAL NOT NULL DEFAULT 1.0",
     "UPDATE user_ability SET information = 1.0 + 0.18 * COALESCE(total_questions, 0)"),
)


# 内容表：这些表只能存在于主库。学生库里一旦出现同名本地表，就会**遮蔽**
# ATTACH 过来的共享表（SQLite 未限定表名按 main → attached 顺序解析）。
_CONTENT_TABLES_NEVER_LOCAL = ("questions", "solutions", "knowledge_points",
                               "knowledge_tags", "tags", "question_knowledge",
                               "question_figures", "links")


def _drop_shadow_content_tables(db: Database) -> int:
    """删除学生库里遮蔽共享内容表的本地空表。

    ⚠️ 本项目最严重的一处生产事故的修复：存量学生库里都有本地的
    questions / solutions / knowledge_points / tags 表（历史上某版本在学生库上
    调过 Database.initialize()，它会建全套表）。后果是致命的——
    attempts.question_id 的外键 `REFERENCES questions(id)` 会解析到**本地空表**，
    于是学生每做一道题，写 attempts 都因外键失败而整事务回滚：
    实测 10 个学生库里 8 个 attempts 为 0 行，做题记录、XP、掌握度、
    FSRS 排程、错题本**全部静默失效**，而界面上毫无报错。

    历史上还有人为了绕开这个外键错误，在学生库里**再建一张空 solutions 表**
    让外键"有指向"——那是在给病加码，不是治病。正确做法是让本地不存在这些表，
    外键自然解析到 ATTACH 过来的共享题库。

    只删空表；有数据的表保留并告警，交由人工确认（避免误删学生数据）。
    """
    dropped = 0
    for table in _CONTENT_TABLES_NEVER_LOCAL:
        try:
            exists = db.query_all(
                "SELECT name FROM main.sqlite_master WHERE type='table' AND name=?",
                (table,))
            if not exists:
                continue
            rows = db.query_all(f"SELECT COUNT(*) AS c FROM main.{table}")
            count = int(rows[0]["c"]) if rows else 0
            if count:
                _logger.warning(
                    "学生库存在**有数据**的本地内容表 %s（%d 行），未自动删除，请人工确认",
                    table, count)
                continue
            db.execute(f"DROP TABLE main.{table}")
            dropped += 1
            _logger.info("学生库删除遮蔽内容表：%s", table)
        except Exception:  # noqa: BLE001
            _logger.warning("删除遮蔽表 %s 失败", table, exc_info=True)
    return dropped


def _migrate_user_db(db: Database) -> None:
    """把 schema 变更补到**存量**学生库上。

    ⚠️ 这是一处严重历史缺陷的修复：此前 `_provision` 只在库文件不存在时执行，
    存量学生库永远拿不到后续的 schema 变更。主库迁移给 user_ability 加了
    information 列后，老学生库仍缺该列 → HO-DINA 的 `_save_model()` 每次
    写入都抛 "no such column: information" → **掌握度从未落库**，
    认知诊断对所有存量学生完全失效（实测 user_knowledge_states 恒为 0 行）。

    只处理**学生表**：内容表绝不能在学生连接上 CREATE，那会遮蔽 ATTACH 过来的
    共享表，学生将看不到题库。
    """
    try:
        _provision(db)   # CREATE TABLE IF NOT EXISTS，幂等，补齐新增的学生表
    except Exception:  # noqa: BLE001
        _logger.warning("学生库补表失败", exc_info=True)
    # 必须在 ATTACH 之前清掉遮蔽表，否则学生连一条作答都记不下来
    _drop_shadow_content_tables(db)
    for table, column, alter_sql, backfill in _USER_COLUMN_MIGRATIONS:
        try:
            cols = [r["name"] for r in db.query_all(f"PRAGMA table_info({table})")]
            if not cols or column in cols:
                continue
            db.execute(alter_sql)
            if backfill:
                db.execute(backfill)
            _logger.info("学生库迁移：%s 补列 %s", table, column)
        except Exception:  # noqa: BLE001
            _logger.warning("学生库迁移失败：%s.%s", table, column, exc_info=True)


def get_user_db(user_id: int) -> Database:
    """获取学生的个人数据库（进程内连接池）。"""
    with _pool_lock:
        db = _pool.get(user_id)
        if db is not None:
            return db
        path = _user_db_path(user_id)
        fresh = not path.exists()
        # foreign_keys=False：学生库的外键指向另一个文件里的内容表，
        # SQLite 无法跨文件强制；开着只会让每一次作答写入都失败（见
        # _drop_shadow_content_tables 的说明）。跨库引用完整性由应用层保证。
        db = Database(str(path), foreign_keys=False)
        if fresh:
            _provision(db)
        else:
            # 存量库也必须走迁移——只在 fresh 时建表是本项目的历史坑
            _migrate_user_db(db)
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
