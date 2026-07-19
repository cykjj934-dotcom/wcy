"""账号体系：纯用户名+密码，无任何个人信息。

v7.0（B2B2C SaaS）：邀请码自助注册已移除——学生账号由机构管理员批量导入/
后台创建。首管理员引导：APEX_ADMIN_TOKEN 已设置须令牌匹配才成为管理员，
未设置时首个建号者即管理员（机构初始化引导路径）。
  * 防爆破锁定落库持久化（auth_throttle 表），重启不清零。
  * 密码 bcrypt(rounds=12)；会话：随机 token 落库 + HttpOnly Cookie，30 天。
  * 防重复：username UNIQUE COLLATE NOCASE
"""

from __future__ import annotations

import os
import re
import secrets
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


_CREATE_USERS = """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        grade TEXT NOT NULL DEFAULT '高三',
        is_active INTEGER NOT NULL DEFAULT 1,
        display_name TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
"""


def ensure_schema(db: Database) -> None:
    global _schema_ready
    if _schema_ready:
        return
    cols = {r["name"] for r in db.query_all("PRAGMA table_info(users)")}
    needs_rebuild = bool(cols) and "id" not in cols
    with db.transaction() as conn:
        if needs_rebuild:
            _logger.warning("检测到旧版 users 表（无 id 列），执行结构迁移…")
            conn.execute("ALTER TABLE users RENAME TO users_legacy")
            conn.execute(_CREATE_USERS)
            conn.execute(
                "INSERT INTO users (username, password_hash, role, grade, is_active, display_name, created_at) "
                "SELECT username, password_hash, "
                "COALESCE(role,'student'), COALESCE(grade,'高三'), "
                "COALESCE(is_active,1), COALESCE(display_name,''), "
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
        conn.execute(_CREATE_THROTTLE)
    _schema_ready = True


_CREATE_THROTTLE = """
    CREATE TABLE IF NOT EXISTS auth_throttle (
        key TEXT PRIMARY KEY,
        fail_count INTEGER NOT NULL DEFAULT 0,
        locked_until REAL NOT NULL DEFAULT 0,
        updated_at REAL NOT NULL DEFAULT 0
    )
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate_username(username: str) -> str | None:
    if not _USERNAME_RE.fullmatch(username or ""):
        return "用户名需为 2-20 位中文/字母/数字/下划线"
    return None


def register(db: Database, username: str, password: str, grade: str,
             admin_token: str = "", ip: str = "-") -> dict[str, Any]:
    """注册/建号。返回 {ok, error?, user?}。

    v7.0（B2B2C SaaS）：邀请码自助注册已移除——学生账号由机构（管理员/教师）
    批量导入或后台创建。首账号引导：APEX_ADMIN_TOKEN 已设置须令牌匹配才成为
    管理员；未设置时首个建号者即管理员（机构初始化的唯一引导路径）。
    """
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

    role = "student"
    env_token = os.environ.get("APEX_ADMIN_TOKEN", "").strip()

    if is_first:
        if env_token:
            if secrets.compare_digest((admin_token or "").strip(), env_token):
                role = "admin"
                _logger.info("首个管理员账号注册：%s（APEX_ADMIN_TOKEN 验证通过）", username)
            else:
                _logger.warning(
                    "首个账号 %s 注册但 APEX_ADMIN_TOKEN 不匹配，默认为 student", username
                )
        else:
            # 零配置部署：首个注册者即管理员。生产环境建议设置 APEX_ADMIN_TOKEN。
            role = "admin"
            _logger.info("首个账号 %s 注册为管理员（未设置 APEX_ADMIN_TOKEN 的零配置模式）", username)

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


def _check_lockout(db: Database, key: str) -> float:
    """返回剩余锁定秒数（0 = 未锁定）。计数落库，重启不清零。"""
    try:
        db.execute(_CREATE_THROTTLE)
        row = db.query_one("SELECT locked_until FROM auth_throttle WHERE key = ?", (key,))
    except Exception:  # noqa: BLE001  # 限流表故障时放行登录本身（密码仍要对）
        _logger.warning("auth_throttle 查询失败，跳过锁定检查", exc_info=True)
        return 0.0
    if not row:
        return 0.0
    return max(0.0, float(row["locked_until"] or 0) - time.time())


def _record_fail(db: Database, key: str) -> None:
    try:
        db.execute(_CREATE_THROTTLE)
        now = time.time()
        # 顺手清理 7 天未活动的过期行，表不会无限膨胀
        db.execute(
            "DELETE FROM auth_throttle WHERE locked_until < ? AND updated_at < ?",
            (now, now - 7 * 86400),
        )
        row = db.query_one(
            "SELECT fail_count, locked_until FROM auth_throttle WHERE key = ?", (key,)
        )
        count = int(row["fail_count"] if row else 0) + 1
        locked_until = float(row["locked_until"] if row else 0.0)
        if count >= _MAX_FAILS:
            locked_until = now + _LOCK_MINUTES * 60
            count = 0
            _logger.warning("连续失败达上限，锁定 %s 分钟：%s", _LOCK_MINUTES, key)
        db.execute(
            "INSERT INTO auth_throttle (key, fail_count, locked_until, updated_at) "
            "VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET "
            "fail_count=excluded.fail_count, locked_until=excluded.locked_until, "
            "updated_at=excluded.updated_at",
            (key, count, locked_until, now),
        )
    except Exception:  # noqa: BLE001
        _logger.warning("auth_throttle 写入失败", exc_info=True)


def _clear_fails(db: Database, key: str) -> None:
    try:
        db.execute("DELETE FROM auth_throttle WHERE key = ?", (key,))
    except Exception:  # noqa: BLE001
        pass


def login(db: Database, username: str, password: str, ip: str = "-") -> dict[str, Any]:
    ensure_schema(db)
    username = (username or "").strip()
    remain = _check_lockout(db, _fail_key(username, ip))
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
        _record_fail(db, _fail_key(username, ip))
        return {"ok": False, "error": "用户名或密码错误"}

    if not row.get("is_active", 1):
        return {"ok": False, "error": "账号已被停用，请联系管理员"}

    _clear_fails(db, _fail_key(username, ip))
    token = secrets.token_hex(32)
    now = _now()
    db.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (token, row["id"], now.isoformat(), (now + timedelta(days=SESSION_DAYS)).isoformat()),
    )
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
    user = {"id": row["id"], "username": row["username"], "role": row["role"], "grade": row["grade"]}
    return {"ok": True, "token": token, "user": user}


def logout(db: Database, token: str) -> None:
    ensure_schema(db)
    if token:
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))


def session_user(db: Database, token: str) -> dict[str, Any] | None:
    if not token:
        return None
    ensure_schema(db)
    row = db.query_one(
        "SELECT u.*, s.expires_at AS session_expires_at "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
        (token,),
    )
    if not row:
        return None
    try:
        if datetime.fromisoformat(row["session_expires_at"]) < _now():
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))
            return None
    except (ValueError, TypeError):
        return None
    if not row.get("is_active", 1):
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))
        return None
    return {"id": row["id"], "username": row["username"], "role": row["role"], "grade": row["grade"]}


def update_grade(db: Database, user_id: int, grade: str) -> bool:
    ensure_schema(db)
    if grade not in STAGES:
        return False
    db.execute("UPDATE users SET grade = ? WHERE id = ?", (grade, user_id))
    return True


def change_password(
    db: Database,
    user_id: int,
    old_password: str,
    new_password: str,
    *,
    ip: str = "-",
    keep_token: str = "",
) -> dict[str, Any]:
    """修改密码：直接比对旧密码哈希，不走登录流程。

    之前的实现借 login() 校验旧密码——会凭空创建再销毁一个会话，且旧密码
    输错会计入登录锁定。这里直接 bcrypt 比对；防爆破仍复用同一套
    锁定计数（毕竟猜的是同一个口令）。

    成功后吊销该用户**其他**会话（keep_token 指当前会话，保留不踢）——
    改密码的常见动机就是怀疑泄露，旧会话必须失效。
    """
    ensure_schema(db)
    row = db.query_one(
        "SELECT username, password_hash FROM users WHERE id = ?", (user_id,)
    )
    if not row:
        return {"ok": False, "error": "用户不存在"}

    remain = _check_lockout(db, _fail_key(row["username"], ip))
    if remain > 0:
        return {"ok": False, "error": f"尝试过于频繁，请 {int(remain // 60) + 1} 分钟后再试"}

    try:
        ok = bcrypt.checkpw(
            old_password.encode("utf-8"), bytes.fromhex(row["password_hash"])
        )
    except (ValueError, TypeError):
        ok = False
    if not ok:
        _record_fail(db, _fail_key(row["username"], ip))
        return {"ok": False, "error": "当前密码不正确"}
    _clear_fails(db, _fail_key(row["username"], ip))

    if len(new_password) < 6:
        return {"ok": False, "error": "新密码至少 6 位"}

    new_hash = bcrypt.hashpw(
        new_password.encode("utf-8"), bcrypt.gensalt(rounds=12)
    ).hex()
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
    if keep_token:
        db.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token != ?",
            (user_id, keep_token),
        )
    else:
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    _logger.info("账号 %s (%d) 修改了密码", row["username"], user_id)
    return {"ok": True}
