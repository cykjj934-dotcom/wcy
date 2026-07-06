"""共享应用上下文（单例）。"""

from __future__ import annotations

import threading
from typing import Any

from apex_db import Database
from apex_main import ApexApp

_app: ApexApp | None = None
_app_lock = threading.Lock()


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


def get_db() -> Database:
    """返回数据库实例。"""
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
