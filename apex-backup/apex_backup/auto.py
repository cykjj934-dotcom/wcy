"""自动备份调度器。

按配置间隔（默认 24 小时）在后台线程里检查并触发备份。备份完成后会
顺带清理过期备份。「是否到期」根据最近一次备份的时间判断，因此即使
程序重启，也不会因为错过定时点而漏备份。
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Callable

from .manager import BackupManager
from .models import BackupInfo

OnComplete = Callable[[BackupInfo], None]
OnError = Callable[[Exception], None]


class AutoBackupScheduler:
    """间隔触发的自动备份调度器。

    Examples:
        >>> # 仅演示 is_due 逻辑，不启动后台线程
        >>> # scheduler = AutoBackupScheduler(manager, interval_hours=24)
        >>> # scheduler.run_if_due()
    """

    def __init__(
        self,
        manager: BackupManager,
        *,
        interval_hours: float = 24.0,
        poll_seconds: float = 60.0,
        on_complete: OnComplete | None = None,
        on_error: OnError | None = None,
        cleanup_after_backup: bool = True,
    ) -> None:
        """初始化调度器。

        Args:
            manager: 备份管理器。
            interval_hours: 备份间隔（小时）。
            poll_seconds: 后台线程检查到期的轮询间隔（秒）。
            on_complete: 备份成功回调，收到 BackupInfo。
            on_error: 备份失败回调，收到异常。
            cleanup_after_backup: 备份后是否自动清理过期备份。
        """
        self.manager = manager
        self.interval = timedelta(hours=interval_hours)
        self.poll_seconds = poll_seconds
        self.on_complete = on_complete
        self.on_error = on_error
        self.cleanup_after_backup = cleanup_after_backup
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def is_due(self, *, now: datetime | None = None) -> bool:
        """是否到达备份时间（无任何历史备份时视为到期）。"""
        now = now or datetime.now()
        infos = self.manager.list_backups()
        if not infos:
            return True
        try:
            latest = datetime.fromisoformat(infos[0].created_at)
        except ValueError:
            return True
        return now - latest >= self.interval

    def run_if_due(self, *, now: datetime | None = None) -> BackupInfo | None:
        """若到期则执行一次备份并返回结果，否则返回 None。

        备份失败时调用 ``on_error`` 回调（如有）并返回 None，不抛异常，
        以免拖垮后台线程。
        """
        if not self.is_due(now=now):
            return None
        try:
            info = self.manager.create_backup(note="自动备份")
        except Exception as exc:  # noqa: BLE001 - 后台任务需吞掉异常
            if self.on_error is not None:
                self.on_error(exc)
            return None
        if self.cleanup_after_backup:
            self.manager.cleanup()
        if self.on_complete is not None:
            self.on_complete(info)
        return info

    # ---- 后台线程控制 ----

    def start(self) -> None:
        """启动后台调度线程（幂等）。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="apex-auto-backup", daemon=True
        )
        self._thread.start()

    def stop(self, *, wait: bool = True) -> None:
        """停止后台调度线程。"""
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=self.poll_seconds + 1)
        self._thread = None

    def _loop(self) -> None:
        # 立即检查一次，之后按 poll_seconds 周期检查。
        while not self._stop.is_set():
            self.run_if_due()
            self._stop.wait(self.poll_seconds)

    def next_backup_eta(self, *, now: datetime | None = None) -> timedelta:
        """距离下次备份的预计时间（已到期返回 0）。"""
        now = now or datetime.now()
        infos = self.manager.list_backups()
        if not infos:
            return timedelta(0)
        try:
            latest = datetime.fromisoformat(infos[0].created_at)
        except ValueError:
            return timedelta(0)
        remaining = (latest + self.interval) - now
        return remaining if remaining > timedelta(0) else timedelta(0)
