"""主应用：把初始化、集成、事件总线整合为统一入口。"""

from __future__ import annotations

from apex_config import AppConfig, get_config
from apex_logger import get_logger

from .events import Events, EventBus
from .exceptions import AppError
from .init import AppInitializer, InitResult
from .integration import AppContext, HealthStatus
from .version import APP_VERSION

_logger = get_logger("apex.main")


class ApexApp:
    """Project Apex 应用门面。"""

    version = APP_VERSION

    def __init__(self, config: AppConfig | None = None) -> None:
        """
        Args:
            config: 应用配置；缺省取全局单例。
        """
        self.config = config or get_config()
        self.events = EventBus()
        self._initializer = AppInitializer(self.config)
        self.context: AppContext | None = None

    def initialize(self) -> InitResult:
        """初始化应用，构建运行上下文，发布 APP_STARTED 事件。"""
        db, result = self._initializer.initialize()
        self.context = AppContext(self.config, db, event_bus=self.events)
        self.events.publish(Events.APP_STARTED, result.to_dict())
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
        """优雅关闭：发布事件并关闭数据库。"""
        self.events.publish(Events.APP_SHUTDOWN, None)
        if self.context is not None:
            self.context.db.close()
            self.context = None
        _logger.info("应用已关闭")

    def launch_ui(self, port: int = 8501) -> None:  # pragma: no cover - 需 streamlit 运行时
        """启动 Streamlit UI（子进程方式，需安装 apex-ui 与 streamlit）。

        Args:
            port: 监听端口，默认 8501。
        """
        import subprocess
        import sys
        from pathlib import Path

        runner = Path(__file__).resolve().parents[2] / "apex-ui" / "run_ui.py"
        if not runner.exists():
            raise AppError(
                f"未找到 UI 启动脚本：{runner}。修复建议：确保 apex-ui/run_ui.py 存在。"
            )
        subprocess.run(
            [sys.executable, "-m", "streamlit", "run", str(runner), "--server.port", str(port)]
        )
