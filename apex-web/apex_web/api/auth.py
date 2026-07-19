"""认证 API：注册 / 登录 / 登出 / 当前用户 / 修改年级与密码。

v5.9 安全加固：
  * 注册接口返回的 user.role 反映新的默认策略（默认 student）
  * 登录接口正确传递 role 信息
"""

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
    admin_token: str = ""   # 仅注册用：设了 APEX_ADMIN_TOKEN 时，凭此领取管理员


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


def require_teacher() -> dict[str, Any]:
    """教师或管理员均可访问。"""
    user = require_login()
    if user.get("role") not in ("admin", "teacher"):
        raise HTTPException(403, "仅教师/管理员可执行此操作")
    return user


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        _COOKIE, token,
        max_age=core_auth.SESSION_DAYS * 86400,
        httponly=True, samesite="lax",
        secure=request.headers.get("X-Forwarded-Proto", "") == "https",
    )


@router.get("/register-policy")
def register_policy() -> dict[str, Any]:
    """公开：注册页策略。v7.0 邀请码已移除，恒返回 invite_required=False。"""
    return {"ok": True, "invite_required": False}


@router.post("/register")
def register(req: Credentials, request: Request, response: Response) -> dict[str, Any]:
    db = get_main_db()
    result = core_auth.register(db, req.username, req.password, req.grade,
                                admin_token=req.admin_token,
                                ip=client_ip(request))
    if not result["ok"]:
        return result
    # 注册成功直接登录
    login_result = core_auth.login(db, req.username.strip(), req.password, client_ip(request))
    if login_result["ok"]:
        _set_session_cookie(response, request, login_result["token"])
    return {"ok": True, "user": result["user"],
            "is_admin": result["user"]["role"] == "admin"}


@router.post("/login")
def login(req: Credentials, request: Request, response: Response) -> dict[str, Any]:
    result = core_auth.login(get_main_db(), req.username, req.password, client_ip(request))
    if not result["ok"]:
        return result
    _set_session_cookie(response, request, result["token"])
    return {"ok": True, "user": result["user"]}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    token = request.cookies.get(_COOKIE, "")
    core_auth.logout(get_main_db(), token)
    response.delete_cookie(_COOKIE)
    return {"ok": True}


@router.get("/me")
def me() -> dict[str, Any]:
    user = require_login()
    return {"ok": True, "user": user}


@router.post("/grade")
def set_grade(req: GradeUpdate) -> dict[str, Any]:
    user = require_login()
    if not core_auth.update_grade(get_main_db(), int(user["id"]), req.grade):
        raise HTTPException(422, f"年级需为：{' / '.join(core_auth.STAGES)}")
    return {"ok": True, "grade": req.grade}


@router.post("/password")
def change_password(req: PasswordChange, request: Request) -> dict[str, Any]:
    """修改密码。旧密码直接比对哈希（不再借道 login 流程），成功后
    吊销本人其他设备的会话，当前会话保留不受影响。"""
    user = require_login()
    return core_auth.change_password(
        get_main_db(),
        int(user["id"]),
        req.old_password,
        req.new_password,
        ip=client_ip(request),
        keep_token=request.cookies.get(_COOKIE, ""),
    )
