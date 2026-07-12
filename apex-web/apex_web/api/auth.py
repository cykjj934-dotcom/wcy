"""认证 API：注册 / 登录 / 登出 / 当前用户 / 修改年级与密码。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from ..core import auth as core_auth
from .context import get_current_user, get_main_db
from .middleware import client_ip

router = APIRouter(prefix="/auth", tags=["auth"])

_COOKIE = "apex_session"


class Credentials(BaseModel):
    username: str
    password: str
    grade: str = "高三"


class GradeUpdate(BaseModel):
    grade: str


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


def require_login() -> dict[str, Any]:
    user = get_current_user()
    if not user:
        raise HTTPException(401, "请先登录")
    return user


def require_admin() -> dict[str, Any]:
    user = require_login()
    if user.get("role") != "admin":
        raise HTTPException(403, "仅管理员可执行此操作")
    return user


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        _COOKIE, token,
        max_age=core_auth.SESSION_DAYS * 86400,
        httponly=True, samesite="lax",
        secure=request.headers.get("X-Forwarded-Proto", "") == "https",
    )


@router.post("/register")
async def register(req: Credentials, request: Request, response: Response) -> dict[str, Any]:
    db = get_main_db()
    result = core_auth.register(db, req.username, req.password, req.grade)
    if not result["ok"]:
        return result
    # 注册成功直接登录
    login_result = core_auth.login(db, req.username.strip(), req.password, client_ip(request))
    if login_result["ok"]:
        _set_session_cookie(response, request, login_result["token"])
    return {"ok": True, "user": result["user"],
            "is_admin": result["user"]["role"] == "admin"}


@router.post("/login")
async def login(req: Credentials, request: Request, response: Response) -> dict[str, Any]:
    result = core_auth.login(get_main_db(), req.username, req.password, client_ip(request))
    if not result["ok"]:
        return result
    _set_session_cookie(response, request, result["token"])
    return {"ok": True, "user": result["user"]}


@router.post("/logout")
async def logout(request: Request, response: Response) -> dict[str, Any]:
    token = request.cookies.get(_COOKIE, "")
    core_auth.logout(get_main_db(), token)
    response.delete_cookie(_COOKIE)
    return {"ok": True}


@router.get("/me")
async def me() -> dict[str, Any]:
    user = require_login()
    return {"ok": True, "user": user}


@router.post("/grade")
async def set_grade(req: GradeUpdate) -> dict[str, Any]:
    user = require_login()
    if not core_auth.update_grade(get_main_db(), int(user["id"]), req.grade):
        raise HTTPException(422, f"年级需为：{' / '.join(core_auth.STAGES)}")
    return {"ok": True, "grade": req.grade}


@router.post("/password")
async def change_password(req: PasswordChange, request: Request) -> dict[str, Any]:
    user = require_login()
    db = get_main_db()
    check = core_auth.login(db, user["username"], req.old_password, client_ip(request))
    if not check["ok"]:
        return {"ok": False, "error": "当前密码不正确"}
    # 校验用的临时会话立即作废
    core_auth.logout(db, check["token"])
    if len(req.new_password) < 6:
        return {"ok": False, "error": "新密码至少 6 位"}
    import bcrypt
    new_hash = bcrypt.hashpw(req.new_password.encode("utf-8"), bcrypt.gensalt(rounds=12)).hex()
    db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user["id"]))
    return {"ok": True}
