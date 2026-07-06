"""apex-main — Project Apex 主入口与集成。

把所有模块整合在一起，提供统一启动入口：应用初始化、模块集成、事件总线、版本管理与
数据迁移、命令行入口。一键启动、开箱即用、模块解耦。

典型用法::

    from apex_main import ApexApp
    app = ApexApp()
    result = app.initialize()        # 配置/数据库/目录/完整性
    print(app.health().to_dict())
    app.shutdown()

命令行::

    apex init | doctor | backup | version | check-update <ver> | start
"""

from __future__ import annotations

from .app import ApexApp
from .events import Events, EventBus
from .exceptions import (
    AppError,
    InitializationError,
    InvalidVersionError,
    MigrationError,
)
from .init import AppInitializer, InitResult
from .integration import SUBSYSTEMS, AppContext, HealthStatus
from .version import (
    APP_VERSION,
    Migration,
    MigrationReport,
    MigrationRunner,
    Version,
    check_update,
    compatibility_strategy,
)

__all__ = [
    "APP_VERSION",
    "AppContext",
    "AppError",
    "AppInitializer",
    "ApexApp",
    "Events",
    "EventBus",
    "HealthStatus",
    "InitResult",
    "InitializationError",
    "InvalidVersionError",
    "Migration",
    "MigrationError",
    "MigrationReport",
    "MigrationRunner",
    "SUBSYSTEMS",
    "Version",
    "check_update",
    "compatibility_strategy",
]

__version__ = APP_VERSION
