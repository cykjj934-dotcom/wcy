"""模块集成：统一上下文、健康检查、子系统注册。"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass

from apex_config import AppConfig
from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.main")

# 各功能子系统对应的包名（用于健康检查的可用性探测）。
SUBSYSTEMS: tuple[str, ...] = (
    "apex_config", "apex_logger", "apex_crypto", "apex_db", "apex_backup", "apex_seed",
    "apex_jobqueue", "apex_math", "apex_math_formula", "apex_graphics",
    "apex_links", "apex_graph", "apex_tags", "apex_fsrs",
    "apex_review_scheduler", "apex_xp", "apex_achievements",
    "apex_library", "apex_mistakes", "apex_import",
    "apex_variant", "apex_review_engine",
    "apex_adaptive", "apex_ollama",
)


@dataclass(slots=True)
class HealthStatus:
    """健康检查结果。"""

    database_ok: bool
    config_ok: bool
    available_modules: list[str]
    missing_modules: list[str]

    @property
    def healthy(self) -> bool:
        return self.database_ok and self.config_ok and not self.missing_modules

    def to_dict(self) -> dict[str, object]:
        return {
            "healthy": self.healthy, "database_ok": self.database_ok,
            "config_ok": self.config_ok,
            "available": len(self.available_modules), "missing": self.missing_modules,
        }


class AppContext:
    """应用运行上下文：持有配置与数据库，提供健康检查。"""

    def __init__(self, config: AppConfig, db: Database) -> None:
        """
        Args:
            config: 应用配置。
            db: 数据库。
        """
        self.config = config
        self.db = db

    def health_check(self) -> HealthStatus:
        """检查数据库、配置与各子系统模块可用性。"""
        database_ok = self._db_ok()
        config_ok = self.config is not None and self.config.data_dir is not None
        available = [m for m in SUBSYSTEMS if importlib.util.find_spec(m) is not None]
        missing = [m for m in SUBSYSTEMS if importlib.util.find_spec(m) is None]
        return HealthStatus(
            database_ok=database_ok, config_ok=bool(config_ok),
            available_modules=available, missing_modules=missing,
        )

    def _db_ok(self) -> bool:
        try:
            self.db.query_one("SELECT 1 AS ok")
            return True
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def subsystems() -> list[str]:
        """返回全部子系统模块名。"""
        return list(SUBSYSTEMS)
