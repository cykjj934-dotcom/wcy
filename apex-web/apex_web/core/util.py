"""通用安全调用工具。"""

from __future__ import annotations

from typing import Callable, TypeVar

T = TypeVar("T")


def safe_call(fn: Callable[[], T], default: T) -> T:
    """安全调用，异常时返回默认值。"""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return default
