"""应用初始化：配置加载、目录就绪、数据库初始化与迁移、完整性检查、首次运行检测。"""

from __future__ import annotations

from dataclasses import dataclass

from apex_config import AppConfig, get_config
from apex_db import CURRENT_SCHEMA_VERSION, Database, migrate, needs_migration
from apex_logger import get_logger

from .exceptions import InitializationError

_logger = get_logger("apex.main")


@dataclass(slots=True)
class InitResult:
    """初始化结果。"""

    first_run: bool
    schema_version: int
    data_dir: str
    integrity_ok: bool
    db_migrated: bool
    seeded: dict[str, int] | None = None  # 首次运行自动填充的各类数量（知识/标签/题库…）

    def to_dict(self) -> dict[str, object]:
        return {
            "first_run": self.first_run, "schema_version": self.schema_version,
            "data_dir": self.data_dir, "integrity_ok": self.integrity_ok,
            "db_migrated": self.db_migrated, "seeded": self.seeded,
        }


class AppInitializer:
    """应用初始化器（开箱即用，零配置可运行）。"""

    def __init__(self, config: AppConfig | None = None) -> None:
        """
        Args:
            config: 应用配置；缺省取全局单例。
        """
        self.config = config or get_config()

    def ensure_directories(self) -> None:
        """确保所有数据目录存在。"""
        for attr in ("data_dir", "backup_dir", "export_dir", "temp_dir",
                     "review_dir", "mindmap_dir"):
            path = getattr(self.config, attr, None)
            if path is not None:
                path.mkdir(parents=True, exist_ok=True)

    def init_database(self) -> tuple[Database, bool]:
        """初始化数据库并按需迁移，返回 (db, 是否迁移过)。"""
        db = Database(self.config.db_path)
        db.initialize()
        migrated = False
        if needs_migration(db):
            migrate(db)
            migrated = True
        return db, migrated

    @staticmethod
    def is_first_run(db: Database) -> bool:
        """是否首次运行（题库为空 / 需初始化）。"""
        from apex_seed import needs_initialization

        return bool(needs_initialization(db))

    @staticmethod
    def integrity_check(db: Database) -> bool:
        """数据库完整性检查（PRAGMA integrity_check）。"""
        try:
            row = db.query_one("PRAGMA integrity_check")
        except Exception:  # noqa: BLE001
            return False
        if not row:
            return False
        value = next(iter(row.keys()))
        return str(row[value]).lower() == "ok"

    def initialize(self, *, seed_on_first_run: bool = True) -> tuple[Database, InitResult]:
        """执行完整初始化流程。

        首次运行时自动填充开箱即用的初始数据（知识点体系、系统标签、成就、
        解题方法论、经典题库）——否则新用户打开就是一个**空库**（无题、无知识点）。
        幂等：apex-seed 各 seed 函数按名称去重，重复运行不会重复写入。

        Args:
            seed_on_first_run: 首次运行是否自动填充种子数据，默认 True。

        Returns:
            ``(db, InitResult)``。

        Raises:
            InitializationError: 数据库初始化失败。
        """
        try:
            self.ensure_directories()
            db, migrated = self.init_database()
        except Exception as exc:  # noqa: BLE001
            raise InitializationError(
                f"应用初始化失败：{exc}。修复建议：检查数据目录权限与磁盘空间。"
            ) from exc

        # 必须在填充种子前判定（run_initialization 会落初始化标记）。
        first_run = self.is_first_run(db)
        seeded: dict[str, int] | None = None
        if first_run and seed_on_first_run:
            seeded = self._seed_initial_data(db)

        result = InitResult(
            first_run=first_run,
            schema_version=CURRENT_SCHEMA_VERSION,
            data_dir=str(self.config.data_dir),
            integrity_ok=self.integrity_check(db),
            db_migrated=migrated,
            seeded=seeded,
        )
        _logger.info("应用初始化完成：%s", result.to_dict())
        return db, result

    @staticmethod
    def _seed_initial_data(db: Database) -> dict[str, int]:
        """首次运行填充种子数据（知识/标签/成就/方法/题库），返回各项数量。

        失败不阻断启动：记录告警并返回已知进度，保证 app 仍能打开。
        """
        try:
            from apex_seed import run_initialization

            report = run_initialization(db)
            _logger.info("首次运行已填充初始数据：%s", report.details)
            return report.details
        except Exception as exc:  # noqa: BLE001 - 种子失败不应阻断启动
            _logger.warning("首次运行自动填充种子数据失败：%s", exc)
            return {}
