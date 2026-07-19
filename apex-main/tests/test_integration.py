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
        assert "apex_review_engine" in SUBSYSTEMS and "apex_db" in SUBSYSTEMS
        assert len(SUBSYSTEMS) >= 12
        # v8.0：apex_ollama 功能已内联到 cockpit.py；其他包已删
        for dead in ("apex_jobqueue", "apex_library",
                     "apex_crypto", "apex_achievements"):
            assert dead not in SUBSYSTEMS

    def test_db_close_then_reconnect(self, ctx: AppContext) -> None:
        """v5.9 起连接按线程惰性重建：close 后再查询会透明重连。

        旧断言（close 后 health_check 必须报 database_ok=False）锁的是
        旧连接模型；现在 close 只回收当前连接，健康检查如实重连成功。
        """
        ctx.db.close()
        status = ctx.health_check()
        assert status.database_ok

    def test_db_failure(self, config: AppConfig, tmp_path) -> None:
        """数据库真打不开时（路径被目录占位），健康检查如实报告。"""
        occupied = tmp_path / "knowledge.db"
        occupied.mkdir()  # 用目录占住 db 文件名，sqlite 永远无法打开
        db = Database(occupied)
        ctx = AppContext(config, db)
        status = ctx.health_check()
        assert not status.database_ok
        db.close()
