"""本地密码锁 API。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ..core.lock import is_locked, unlock, set_password, disable_password, reset_password

router = APIRouter(prefix="/lock", tags=["local-lock"])


@router.get("/status")
def lock_status() -> dict[str, Any]:
    """获取密码锁状态。"""
    from .context import get_db
    db = get_db()
    return {"locked": is_locked(db)}


@router.post("/unlock")
def lock_unlock(password: dict[str, str]) -> dict[str, Any]:
    """解锁。"""
    from .context import get_db
    db = get_db()
    pwd = password.get("password", "")
    if not pwd:
        return {"ok": False, "error": "密码不能为空"}
    success = unlock(db, pwd)
    return {"ok": success} if success else {"ok": False, "error": "密码错误"}


@router.post("/set")
def lock_set(password: dict[str, str]) -> dict[str, Any]:
    """设置密码。"""
    from .context import get_db
    db = get_db()
    pwd = password.get("password", "")
    if not pwd or len(pwd) < 4:
        return {"ok": False, "error": "密码至少 4 个字符"}
    success = set_password(db, pwd)
    return {"ok": success}


@router.post("/disable")
def lock_disable(password: dict[str, str]) -> dict[str, Any]:
    """禁用密码锁。"""
    from .context import get_db
    db = get_db()
    pwd = password.get("password", "")
    success = disable_password(db, pwd)
    return {"ok": success} if success else {"ok": False, "error": "密码错误"}


@router.post("/reset-admin")
def lock_reset_admin() -> dict[str, Any]:
    """管理员重置密码锁（清除所有锁数据）。"""
    from .context import get_db
    db = get_db()
    reset_password(db)
    return {"ok": True}
