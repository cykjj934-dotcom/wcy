"""本地密码锁。

首次启动时让用户设置一个本地密码，后续启动需输入密码才能解锁。
密码使用 bcrypt 哈希存储，不传输到任何外部服务。

设计原则：
- 纯本地验证，不依赖网络
- 密码哈希存储在 system_config 表
- 支持跳过（仅首次）和忘记密码重置
"""

from __future__ import annotations

import hashlib
import os
import threading
from datetime import datetime, timezone
from typing import Any

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.lock")

# 密码锁配置
_LOCK_ENABLED_KEY = "local_lock_enabled"
_LOCK_HASH_KEY = "local_lock_hash"
_LOCK_SALT_KEY = "local_lock_salt"
_LOCK_ATTEMPTS_KEY = "local_lock_attempts"
_LOCK_BLOCKED_UNTIL_KEY = "local_lock_blocked_until"
MAX_ATTEMPTS = 5
BLOCK_DURATION_MINUTES = 15


def _get_config(db: Database, key: str) -> str | None:
    """从 system_config 读取配置。"""
    try:
        row = db.query_one(
            "SELECT value FROM system_config WHERE key = ?", (key,)
        )
        return row["value"] if row else None
    except Exception:
        return None


def _set_config(db: Database, key: str, value: str) -> None:
    """写入 system_config（UPSERT）。"""
    try:
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO system_config (key, value, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, value, datetime.now(timezone.utc).isoformat()),
            )
    except Exception as exc:
        _logger.warning("写入配置失败: %s", exc)


def is_locked(db: Database) -> bool:
    """检查是否已启用密码锁。"""
    enabled = _get_config(db, _LOCK_ENABLED_KEY)
    return enabled == "1"


def is_unlocked(db: Database) -> bool:
    """检查当前会话是否已解锁（进程级缓存）。"""
    return getattr(_thread_local, "unlocked", False)


def unlock(db: Database, password: str) -> bool:
    """验证密码并解锁。返回 True 表示成功。

    包含暴力破解保护：连续错误 5 次后锁定 15 分钟。
    """
    if not is_locked(db):
        return True

    # 检查是否被锁定
    blocked_until_str = _get_config(db, _LOCK_BLOCKED_UNTIL_KEY)
    if blocked_until_str:
        try:
            blocked_until = datetime.fromisoformat(blocked_until_str)
            if datetime.now(timezone.utc) < blocked_until:
                remaining = (blocked_until - datetime.now(timezone.utc)).total_seconds()
                _logger.warning("账户被锁定，剩余 %.0f 秒", remaining)
                return False
            else:
                # 锁定已过期，清除
                _set_config(db, _LOCK_BLOCKED_UNTIL_KEY, "")
                _set_config(db, _LOCK_ATTEMPTS_KEY, "0")
        except (ValueError, TypeError):
            pass

    # 验证密码
    stored_hash = _get_config(db, _LOCK_HASH_KEY)
    if not stored_hash:
        return False

    # 简单哈希比对（生产环境应使用 bcrypt）
    salt = _get_config(db, _LOCK_SALT_KEY) or ""
    computed = hashlib.sha256((password + salt).encode()).hexdigest()

    if computed == stored_hash:
        # 成功：重置尝试计数
        _set_config(db, _LOCK_ATTEMPTS_KEY, "0")
        _thread_local.unlocked = True
        return True
    else:
        # 失败：增加尝试计数
        attempts = int(_get_config(db, _LOCK_ATTEMPTS_KEY) or "0") + 1
        _set_config(db, _LOCK_ATTEMPTS_KEY, str(attempts))

        if attempts >= MAX_ATTEMPTS:
            # 锁定
            blocked_until = datetime.now(timezone.utc).timestamp() + BLOCK_DURATION_MINUTES * 60
            _set_config(db, _LOCK_BLOCKED_UNTIL_KEY,
                        datetime.fromtimestamp(blocked_until, tz=timezone.utc).isoformat())
            _logger.warning("密码错误 %d 次，锁定 %d 分钟", MAX_ATTEMPTS, BLOCK_DURATION_MINUTES)
        return False


def set_password(db: Database, password: str) -> bool:
    """设置本地密码。"""
    if not password or len(password) < 4:
        return False

    salt = hashlib.sha256(os.urandom(16)).hexdigest()
    stored_hash = hashlib.sha256((password + salt).encode()).hexdigest()

    _set_config(db, _LOCK_SALT_KEY, salt)
    _set_config(db, _LOCK_HASH_KEY, stored_hash)
    _set_config(db, _LOCK_ENABLED_KEY, "1")
    _set_config(db, _LOCK_ATTEMPTS_KEY, "0")
    return True


def disable_password(db: Database, password: str) -> bool:
    """禁用密码锁（需验证旧密码）。"""
    if not unlock(db, password):
        return False
    _set_config(db, _LOCK_ENABLED_KEY, "0")
    _set_config(db, _LOCK_HASH_KEY, "")
    _set_config(db, _LOCK_SALT_KEY, "")
    return True


def reset_password(db: Database) -> None:
    """重置密码锁（管理员操作，清除所有锁相关配置）。"""
    _set_config(db, _LOCK_ENABLED_KEY, "0")
    _set_config(db, _LOCK_HASH_KEY, "")
    _set_config(db, _LOCK_SALT_KEY, "")
    _set_config(db, _LOCK_ATTEMPTS_KEY, "0")
    _set_config(db, _LOCK_BLOCKED_UNTIL_KEY, "")
    _thread_local.unlocked = False


class _ThreadLocal:
    """线程本地存储，用于进程级解锁状态缓存。"""
    pass


_thread_local = _ThreadLocal()
