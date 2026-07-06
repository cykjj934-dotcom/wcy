"""线程池执行器与取消令牌。

基于 ``concurrent.futures.ThreadPoolExecutor``（纯 Python，零依赖）。
线程无法被强制杀死，因此取消是「协作式」的：任务通过进度回调或
显式检查 :class:`CancelToken` 来感知取消请求并主动退出。
"""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable


class CancelToken:
    """协作式取消令牌。任务可定期检查 :meth:`is_cancelled` 主动退出。"""

    __slots__ = ("_event",)

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        """请求取消。"""
        self._event.set()

    def is_cancelled(self) -> bool:
        """是否已被请求取消。"""
        return self._event.is_set()


class Executor:
    """线程池执行器封装，跟踪每个任务的 Future 与取消令牌。"""

    def __init__(self, max_workers: int = 4) -> None:
        """创建执行器。

        Args:
            max_workers: 最大并发线程数。
        """
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="apex-job"
        )
        self._futures: dict[str, Future] = {}
        self._tokens: dict[str, CancelToken] = {}
        self._lock = threading.Lock()

    def submit(self, job_id: str, fn: Callable[..., object]) -> Future:
        """提交任务到线程池，记录其 Future 与取消令牌。"""
        token = CancelToken()
        with self._lock:
            self._tokens[job_id] = token
            future = self._pool.submit(fn)
            self._futures[job_id] = future
        future.add_done_callback(lambda _f, jid=job_id: self._cleanup(jid))
        return future

    def token_for(self, job_id: str) -> CancelToken | None:
        """获取某任务的取消令牌。"""
        with self._lock:
            return self._tokens.get(job_id)

    def request_cancel(self, job_id: str) -> str:
        """请求取消任务。

        Returns:
            ``"pending_cancelled"``：任务尚未开始，已直接撤销；
            ``"running_cancelling"``：任务执行中，已发出协作取消信号；
            ``"absent"``：执行器中已无此任务（可能已完成）。
        """
        with self._lock:
            future = self._futures.get(job_id)
            token = self._tokens.get(job_id)
        if token is not None:
            token.cancel()
        if future is None:
            return "absent"
        if future.cancel():  # 仅当任务仍在排队、未开始时成功
            return "pending_cancelled"
        if future.done():
            return "absent"
        return "running_cancelling"

    def _cleanup(self, job_id: str) -> None:
        with self._lock:
            self._futures.pop(job_id, None)
            self._tokens.pop(job_id, None)

    def active_count(self) -> int:
        """当前仍被跟踪（未完成）的任务数。"""
        with self._lock:
            return len(self._futures)

    def shutdown(self, *, wait: bool = True) -> None:
        """关闭线程池。"""
        self._pool.shutdown(wait=wait)
