"""事件总线：模块间松耦合通信（发布/订阅）。

线程安全；订阅者异常被隔离（记录日志后继续），不影响其他订阅者与发布方。
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from apex_logger import get_logger

_logger = get_logger("apex.main")

Handler = Callable[[Any], None]


class EventBus:
    """简单的进程内事件总线。"""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = {}
        self._lock = threading.RLock()

    def subscribe(self, event: str, handler: Handler) -> Callable[[], None]:
        """订阅事件，返回取消订阅的函数。

        Args:
            event: 事件名。
            handler: 处理函数，收到 payload。

        Returns:
            调用即可取消该订阅的函数。
        """
        with self._lock:
            self._handlers.setdefault(event, []).append(handler)

        def _unsubscribe() -> None:
            self.unsubscribe(event, handler)

        return _unsubscribe

    def once(self, event: str, handler: Handler) -> Callable[[], None]:
        """订阅一次性事件（触发后自动取消）。"""

        def _wrapper(payload: Any) -> None:
            self.unsubscribe(event, _wrapper)
            handler(payload)

        return self.subscribe(event, _wrapper)

    def unsubscribe(self, event: str, handler: Handler) -> bool:
        """取消订阅，成功返回 True。"""
        with self._lock:
            handlers = self._handlers.get(event)
            if handlers and handler in handlers:
                handlers.remove(handler)
                return True
        return False

    def publish(self, event: str, payload: Any = None) -> int:
        """发布事件，返回成功调用的订阅者数量（异常被隔离）。"""
        with self._lock:
            handlers = list(self._handlers.get(event, []))
        invoked = 0
        for handler in handlers:
            try:
                handler(payload)
                invoked += 1
            except Exception as exc:  # noqa: BLE001 - 隔离订阅者异常
                _logger.warning("事件订阅者异常（event=%s）：%s", event, exc)
        return invoked

    def handler_count(self, event: str) -> int:
        """某事件的订阅者数量。"""
        with self._lock:
            return len(self._handlers.get(event, []))

    def clear(self, event: str | None = None) -> None:
        """清空某事件（或全部）的订阅者。"""
        with self._lock:
            if event is None:
                self._handlers.clear()
            else:
                self._handlers.pop(event, None)


# 常用事件名常量。
class Events:
    """标准事件名。"""

    QUESTION_ADDED = "question.added"
    ATTEMPT_RECORDED = "attempt.recorded"
    BACKUP_CREATED = "backup.created"
    REVIEW_GENERATED = "review.generated"
    XP_GAINED = "xp.gained"
    LEVEL_UP = "level.up"
    APP_STARTED = "app.started"
    APP_SHUTDOWN = "app.shutdown"
