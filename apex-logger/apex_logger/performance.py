"""性能计时与内存监控工具。"""

from __future__ import annotations

import functools
import logging
import time
import tracemalloc
from contextlib import contextmanager
from typing import Callable, Iterator, TypeVar

from .logger import get_logger

F = TypeVar("F", bound=Callable[..., object])


def timed(
    _func: F | None = None,
    *,
    logger: logging.Logger | None = None,
    level: int = logging.INFO,
    label: str | None = None,
) -> Callable[[F], F] | F:
    """函数耗时统计装饰器，一行代码即可记录执行时长。

    支持 ``@timed`` 与 ``@timed(label="...")`` 两种写法。

    Args:
        logger: 使用的日志器，缺省取 ``apex.performance``。
        level: 记录级别。
        label: 自定义标签，缺省用函数全名。

    Returns:
        包装后的函数，行为不变但会记录耗时。

    Examples:
        >>> @timed(label="demo")
        ... def work():
        ...     return 1
        >>> work()
        1
    """

    def decorator(func: F) -> F:
        log = logger or get_logger("apex.performance")
        name = label or f"{func.__module__}.{func.__qualname__}"

        @functools.wraps(func)
        def wrapper(*args: object, **kwargs: object) -> object:
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000
                log.log(level, "⏱ %s 耗时 %.2f ms", name, elapsed_ms)

        return wrapper  # type: ignore[return-value]

    if _func is not None:  # 以 @timed 形式（无括号）使用
        return decorator(_func)
    return decorator


@contextmanager
def measure(name: str, *, logger: logging.Logger | None = None, level: int = logging.INFO) -> Iterator[None]:
    """计时上下文管理器：``with measure("步骤名"): ...``。"""
    log = logger or get_logger("apex.performance")
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000
        log.log(level, "⏱ %s 耗时 %.2f ms", name, elapsed_ms)


@contextmanager
def track_memory(
    name: str,
    *,
    logger: logging.Logger | None = None,
    level: int = logging.INFO,
) -> Iterator[None]:
    """内存监控上下文：记录代码块内的内存使用峰值。

    Args:
        name: 监控标签。
        logger: 日志器。
        level: 记录级别。

    Examples:
        >>> with track_memory("load"):
        ...     data = [0] * 1000
    """
    log = logger or get_logger("apex.performance")
    started_here = not tracemalloc.is_tracing()
    if started_here:
        tracemalloc.start()
    try:
        yield
    finally:
        current, peak = tracemalloc.get_traced_memory()
        if started_here:
            tracemalloc.stop()
        log.log(
            level,
            "🧠 %s 内存：当前 %.1f KB，峰值 %.1f KB",
            name,
            current / 1024,
            peak / 1024,
        )
