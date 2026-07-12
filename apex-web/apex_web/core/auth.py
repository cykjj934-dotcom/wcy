"""账号体系：纯用户名+密码，无任何个人信息。

设计：
  * users/sessions 存在主库（content db）；密码 bcrypt(rounds=12)
  * 第一个注册的账号自动成为管理员（即软件所有者），此后全部是学生
  * 会话：不透明随机 token 落库 + HttpOnly Cookie，30 天有效
  * 防爆破：同一 用户名+IP 连错 8 次锁 15 分钟（进程内计数，重启即清）
  * 防重复：username UNIQUE COLLATE NOCASE（"Abc"和"abc"视为同名）
"""

from __future__ import annotations

import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.auth")

SESSION_DAYS = 30
_MAX_FAILS = 8
_LOCK_MINUTES = 15

# 学习阶段（决定题目可见范围，见 core/grade.py）
STAGES = ("高一上", "高一下", "高二上", "高二下", "高三")

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_一-龥]{2,20}$")

_schema_ready = False

_fail_lock = threading.Lock()
_fails: dict[str, tuple[int, float]] = {}  # key=f"{username}|{ip}" → (count, locked_until_ts)


_CREATE_USERS = """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        grade TEXT NOT NULL DEFAULT '高三',
        created_at TEXT NOT NULL
    )
"""


def ensure_schema(db: Database) -> None:
    global _schema_ready
    if _schema_ready:
        return
    # 迁移：早期版本的 users 表以 username 为主键、无 id 列 → 重建并保留账号。
    # 会话里的 user_id 映射随 id 重排失效，全部作废（用户重新登录一次即可）。
    cols = {r["name"] for r in db.query_all("PRAGMA table_info(users)")}
    needs_rebuild = bool(cols) and "id" not in cols
    with db.transaction() as conn:
        if needs_rebuild:
            _logger.warning("检测到旧版 users 表（无 id 列），执行结构迁移…")
            conn.execute("ALTER TABLE users RENAME TO users_legacy")
            conn.execute(_CREATE_USERS)
            conn.execute(
                "INSERT INTO users (username, password_hash, role, grade, created_at) "
                "SELECT username, password_hash, "
                "COALESCE(role,'student'), COALESCE(grade,'高三'), "
                "COALESCE(created_at, datetime('now')) FROM users_legacy"
            )
            conn.execute("DROP TABLE users_legacy")
            conn.execute("DROP TABLE IF EXISTS sessions")
        conn.execute(_CREATE_USERS)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
    _schema_ready = True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate_username(username: str) -> str | None:
    """返回错误信息；合法返回 None。"""
    if not _USERNAME_RE.fullmatch(username or ""):
        return "用户名需为 2-20 位中文/字母/数字/下划线"
    return None


def register(db: Database, username: str, password: str, grade: str) -> dict[str, Any]:
    """注册。返回 {ok, error?, user?}。第一个账号自动成为管理员。"""
    ensure_schema(db)
    username = (username or "").strip()
    err = validate_username(username)
    if err:
        return {"ok": False, "error": err}
    if not password or len(password) < 6:
        return {"ok": False, "error": "密码至少 6 位"}
    if grade not in STAGES:
        grade = "高三"

    pwd_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).hex()
    is_first = (db.query_one("SELECT COUNT(*) AS c FROM users") or {"c": 0})["c"] == 0
    role = "admin" if is_first else "student"
    try:
        cur = db.execute(
            "INSERT INTO users (username, password_hash, role, grade, created_at) VALUES (?,?,?,?,?)",
            (username, pwd_hash, role, grade, _now().isoformat()),
        )
    except Exception:  # noqa: BLE001  # UNIQUE 冲突
        return {"ok": False, "error": "用户名已被占用，换一个吧"}
    user_id = int(cur.lastrowid)
    _logger.info("新账号注册：%s（%s，%s）", username, role, grade)
    return {"ok": True, "user": {"id": user_id, "username": username, "role": role, "grade": grade}}


def _fail_key(username: str, ip: str) -> str:
    return f"{(username or '').lower()}|{ip}"


def _check_lockout(username: str, ip: str) -> float:
    """返回剩余锁定秒数（0 表示未锁）。"""
    with _fail_lock:
        entry = _fails.get(_fail_key(username, ip))
        if not entry:
            return 0
        _, locked_until = entry
        remain = locked_until - time.monotonic()
        return max(0.0, remain)


def _record_fail(username: str, ip: str) -> None:
    key = _fail_key(username, ip)
    with _fail_lock:
        count, locked_until = _fails.get(key, (0, 0.0))
        count += 1
        if count >= _MAX_FAILS:
            locked_until = time.monotonic() + _LOCK_MINUTES * 60
            count = 0
            _logger.warning("登录连续失败，锁定 %s 分钟：%s", _LOCK_MINUTES, key)
        _fails[key] = (count, locked_until)
        # 防内存膨胀
        if len(_fails) > 10000:
            _fails.clear()


def _clear_fails(username: str, ip: str) -> None:
    with _fail_lock:
        _fails.pop(_fail_key(username, ip), None)


def login(db: Database, username: str, password: str, ip: str = "-") -> dict[str, Any]:
    """登录。返回 {ok, error?, token?, user?}。"""
    ensure_schema(db)
    username = (username or "").strip()
    remain = _check_lockout(username, ip)
    if remain > 0:
        return {"ok": False, "error": f"尝试过于频繁，请 {int(remain // 60) + 1} 分钟后再试"}

    row = db.query_one("SELECT * FROM users WHERE username = ?", (username,))
    ok = False
    if row:
        try:
            ok = bcrypt.checkpw(password.encode("utf-8"), bytes.fromhex(row["password_hash"]))
        except (ValueError, TypeError):
            ok = False
    if not ok:
        _record_fail(username, ip)
        return {"ok": False, "error": "用户名或密码错误"}

    _clear_fails(username, ip)
    token = secrets.token_hex(32)
    now = _now()
    db.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (token, row["id"], now.isoformat(), (now + timedelta(days=SESSION_DAYS)).isoformat()),
    )
    # 顺手清理该用户的过期会话
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
    user = {"id": row["id"], "username": row["username"], "role": row["role"], "grade": row["grade"]}
    return {"ok": True, "token": token, "user": user}


def logout(db: Database, token: str) -> None:
    ensure_schema(db)
    if token:
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))


def session_user(db: Database, token: str) -> dict[str, Any] | None:
    """由会话 token 解析用户；无效/过期返回 None。"""
    if not token:
        return None
    ensure_schema(db)
    row = db.query_one(
        "SELECT u.id, u.username, u.role, u.grade, s.expires_at "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,),
    )
    if not row:
        return None
    try:
        if datetime.fromisoformat(row["expires_at"]) < _now():
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None
    except (ValueError, TypeError):
        return None
    return {"id": row["id"], "username": row["username"], "role": row["role"], "grade": row["grade"]}


def update_grade(db: Database, user_id: int, grade: str) -> bool:
    ensure_schema(db)
    if grade not in STAGES:
        return False
    db.execute("UPDATE users SET grade = ? WHERE id = ?", (grade, user_id))
    return True
