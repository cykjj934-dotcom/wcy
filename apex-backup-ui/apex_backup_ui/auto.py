"""自动备份设置：从应用配置构建调度器，提供保留策略概览。"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from apex_backup import AutoBackupScheduler

from .manager import BackupUIManager
from .models import AutoBackupConfig


def config_from_app(app_config: Any) -> AutoBackupConfig:
    """从 apex-config 的 AppConfig 读取自动备份设置。

    Args:
        app_config: AppConfig（或任意含相应属性的对象）。

    Returns:
        :class:`AutoBackupConfig`。
    """
    return AutoBackupConfig(
        enabled=bool(getattr(app_config, "auto_backup_enabled", True)),
        interval_hours=int(getattr(app_config, "auto_backup_interval_hours", 24)),
        keep_days=int(getattr(app_config, "backup_keep_days", 30)),
        keep_count=int(getattr(app_config, "backup_keep_count", 10)),
        encrypt=bool(getattr(app_config, "db_encryption", False)),
    )


def build_scheduler(
    ui_manager: BackupUIManager,
    config: AutoBackupConfig,
    *,
    poll_seconds: float = 60.0,
) -> AutoBackupScheduler:
    """根据配置构建（但不启动）自动备份调度器。

    Args:
        ui_manager: 备份 UI 管理器（提供底层 BackupManager）。
        config: 自动备份配置。
        poll_seconds: 后台轮询间隔。

    Returns:
        未启动的 :class:`AutoBackupScheduler`（调用 ``.start()`` 启动）。
    """
    return AutoBackupScheduler(
        ui_manager.manager,
        interval_hours=float(config.interval_hours),
        poll_seconds=poll_seconds,
        cleanup_after_backup=True,
    )


def retention_summary(config: AutoBackupConfig) -> str:
    """返回保留策略的人类可读概览。"""
    return config.summary()


def next_backup_eta(
    scheduler: AutoBackupScheduler, *, now: datetime | None = None
) -> timedelta:
    """距离下次自动备份的预计时间。"""
    return scheduler.next_backup_eta(now=now)
