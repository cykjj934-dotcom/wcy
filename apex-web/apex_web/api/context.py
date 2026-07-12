"""共享应用上下文（单例）+ 会话级用户上下文。

多用户架构下 get_db() 的语义：
  * 管理员 / 未登录（仅公开端点可达）→ 主库（内容库，也是管理员个人库）
  * 学生 → 各自独立的个人库（ATTACH 主库为 ct，内容表自动透传，见 core/userdb.py）
业务代码继续无差别调用 get_db()，用户路由由 AuthMiddleware 写入 contextvar。
"""

from __future__ import annotations

import threading
from contextvars import ContextVar
from typing import Any

from apex_db import Database
from apex_main import ApexApp

_app: ApexApp | None = None
_app_lock = threading.Lock()

_current_user: ContextVar[dict | None] = ContextVar("apex_current_user", default=None)


def set_current_user(user: dict | None):
    """AuthMiddleware 每请求调用；返回 token 供 finally 里 reset。"""
    return _current_user.set(user)


def reset_current_user(token) -> None:
    _current_user.reset(token)


def get_current_user() -> dict | None:
    return _current_user.get()


def get_context() -> Any:
    """返回已初始化的 Apex AppContext（进程级单例）。

    线程安全：使用 Lock 确保只初始化一次。
    """
    global _app
    if _app is None:
        with _app_lock:
            # Double-check locking
            if _app is None:
                _app = ApexApp()
                _app.initialize()
    return _app.context


def set_app(app: ApexApp | None) -> None:
    """供 server lifespan 设置单例。"""
    global _app
    with _app_lock:
        _app = app


def get_main_db() -> Database:
    """主库（共享内容库 = 管理员个人库）。账号/会话/内容管理固定用它。"""
    return get_context().db


def get_db() -> Database:
    """返回当前请求所属用户的数据库实例（见模块 docstring）。"""
    user = _current_user.get()
    if user and user.get("role") == "student":
        from apex_web.core.userdb import get_user_db
        return get_user_db(int(user["id"]))
    return get_context().db


def get_config() -> Any:
    """返回应用配置（apex_config 活单例）。

    关键：``set_api_key`` / ``update_config`` 内部以 ``model_copy`` 生成**新**配置对象
    并替换单例，而 ``ApexApp.context.config`` 仍指向旧对象。所以这里必须读 apex_config
    的活单例，设置页改完 Key / 模型才能即时生效；读不到时退回 context 持有的配置。
    """
    try:
        from apex_config import get_config as _live_config

        return _live_config()
    except Exception:  # noqa: BLE001
        return get_context().config
