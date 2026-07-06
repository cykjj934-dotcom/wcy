"""自动备份调度器测试。"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path

from apex_backup import AutoBackupScheduler, BackupManager


def test_due_when_no_backups(manager: BackupManager) -> None:
    sched = AutoBackupScheduler(manager, interval_hours=24)
    assert sched.is_due() is True


def test_run_if_due_creates_backup(manager: BackupManager) -> None:
    completed = []
    sched = AutoBackupScheduler(
        manager, interval_hours=24, on_complete=completed.append
    )
    info = sched.run_if_due()
    assert info is not None
    assert len(completed) == 1
    # 刚备份完，不再到期
    assert sched.is_due() is False
    assert sched.run_if_due() is None


def test_not_due_within_interval(manager: BackupManager) -> None:
    manager.create_backup()
    sched = AutoBackupScheduler(manager, interval_hours=24)
    # 用 now 略晚于备份时间，但小于 interval
    assert sched.is_due(now=datetime.now() + timedelta(hours=1)) is False
    # 超过 interval 后到期
    assert sched.is_due(now=datetime.now() + timedelta(hours=25)) is True


def test_next_backup_eta(manager: BackupManager) -> None:
    manager.create_backup()
    sched = AutoBackupScheduler(manager, interval_hours=24)
    eta = sched.next_backup_eta()
    assert timedelta(0) < eta <= timedelta(hours=24)


def test_on_error_called(populated_db: Path, tmp_path: Path) -> None:
    mgr = BackupManager(tmp_path / "missing.db", backup_dir=tmp_path / "b")
    errors = []
    sched = AutoBackupScheduler(mgr, on_error=errors.append)
    # 源库不存在 -> 备份失败 -> on_error 被调用，且不抛异常
    assert sched.run_if_due() is None
    assert len(errors) == 1


def test_start_stop_thread(manager: BackupManager) -> None:
    sched = AutoBackupScheduler(manager, interval_hours=24, poll_seconds=0.05)
    sched.start()
    # 给后台线程一点时间触发首次备份
    deadline = time.time() + 2
    while time.time() < deadline and not manager.list_backups():
        time.sleep(0.02)
    sched.stop()
    assert len(manager.list_backups()) >= 1
