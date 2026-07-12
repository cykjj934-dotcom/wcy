"""apex-main 集成（上下文/健康检查）测试。"""

from __future__ import annotations

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate

from apex_main import AppContext, SUBSYSTEMS


@pytest.fixture()
def ctx(config: AppConfig) -> AppContext:
    db = Database(config.db_path)
    db.initialize()
    migrate(db)
    return AppContext(config, db)


class TestAppContext:
    def test_health_check(self, ctx: AppContext) -> None:
        status = ctx.health_check()
        assert status.database_ok
        assert "apex_db" in status.available_modules
        ctx.db.close()

    def test_subsystems(self) -> None:
        assert "apex_ollama" in SUBSYSTEMS and "apex_review_engine" in SUBSYSTEMS
        # v5.7 死包手术后剩余 19 个子系统
        assert len(SUBSYSTEMS) >= 15
        for dead in ("apex_jobqueue", "apex_library", "apex_links", "apex_tags", "apex_backup"):
            assert dead not in SUBSYSTEMS

    def test_db_failure(self, ctx: AppContext) -> None:
        ctx.db.close()
        status = ctx.health_check()
        assert not status.database_ok
