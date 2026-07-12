"""主应用：把初始化、集成整合为统一入口。"""

from __future__ import annotations

from apex_config import AppConfig, get_config
from apex_logger import get_logger

from .exceptions import AppError
from .init import AppInitializer, InitResult
from .integration import AppContext, HealthStatus
from .version import APP_VERSION

_logger = get_logger("apex.main")


class ApexApp:
    """Project Apex 应用门面。"""

    version = APP_VERSION

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or get_config()
        self._initializer = AppInitializer(self.config)
        self.context: AppContext | None = None

    def initialize(self) -> InitResult:
        """初始化应用，构建运行上下文。"""
        db, result = self._initializer.initialize()
        self.context = AppContext(self.config, db)
        return result

    def health(self) -> HealthStatus:
        """健康检查（需先 initialize）。

        Raises:
            AppError: 尚未初始化。
        """
        if self.context is None:
            raise AppError("应用尚未初始化。修复建议：先调用 initialize()。")
        return self.context.health_check()

    def shutdown(self) -> None:
        """优雅关闭：关闭数据库。"""
        if self.context is not None:
            self.context.db.close()
            self.context = None
        _logger.info("应用已关闭")
