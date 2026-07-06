"""apex-main 初始化 + 应用门面测试。"""

from __future__ import annotations

from apex_config import AppConfig

from apex_main import ApexApp, AppError, AppInitializer
from apex_main.app import ApexApp as ApexAppCls

import pytest


class TestAppInitializer:
    def test_ensure_directories(self, config: AppConfig) -> None:
        AppInitializer(config).ensure_directories()
        assert config.data_dir.exists()
        assert config.backup_dir.exists()
        assert config.export_dir.exists()

    def test_init_database(self, config: AppConfig) -> None:
        db, migrated = AppInitializer(config).init_database()
        try:
            assert db.query_one("SELECT 1 AS x")["x"] == 1
            assert isinstance(migrated, bool)
        finally:
            db.close()

    def test_first_run_true(self, config: AppConfig) -> None:
        init = AppInitializer(config)
        db, _ = init.init_database()
        try:
            assert init.is_first_run(db) is True  # 空库
        finally:
            db.close()

    def test_integrity_check(self, config: AppConfig) -> None:
        init = AppInitializer(config)
        db, _ = init.init_database()
        try:
            assert init.integrity_check(db) is True
        finally:
            db.close()

    def test_full_initialize(self, config: AppConfig) -> None:
        db, result = AppInitializer(config).initialize()
        try:
            assert result.first_run and result.integrity_ok
            assert result.schema_version >= 1
        finally:
            db.close()


class TestApexApp:
    def test_initialize(self, app: ApexApp) -> None:
        result = app.initialize()
        assert result.integrity_ok
        assert app.context is not None

    def test_health_before_init_raises(self, app: ApexApp) -> None:
        with pytest.raises(AppError):
            app.health()

    def test_health_after_init(self, app: ApexApp) -> None:
        app.initialize()
        status = app.health()
        assert status.database_ok and status.config_ok

    def test_shutdown(self, app: ApexApp) -> None:
        app.initialize()
        app.shutdown()
        assert app.context is None

    def test_version_attr(self) -> None:
        assert ApexAppCls.version

    def test_app_started_event(self, app: ApexApp) -> None:
        fired = []
        app.events.subscribe("app.started", lambda p: fired.append(p))
        app.initialize()
        assert len(fired) == 1
