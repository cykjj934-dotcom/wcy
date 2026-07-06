"""apex-main 集成（上下文/健康/事件/CLI）测试。"""

from __future__ import annotations

import pytest

from apex_config import AppConfig
from apex_db import Database, migrate

from apex_main import AppContext, EventBus, Events, SUBSYSTEMS
from apex_main.cli import build_parser, cmd_backup, cmd_doctor, cmd_init, cmd_version, main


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
        assert "apex_io" in SUBSYSTEMS and "apex_review_engine" in SUBSYSTEMS
        assert len(SUBSYSTEMS) >= 30

    def test_db_failure(self, ctx: AppContext) -> None:
        ctx.db.close()
        status = ctx.health_check()
        assert not status.database_ok


class TestEventBus:
    def test_subscribe_publish(self) -> None:
        bus = EventBus()
        received = []
        bus.subscribe("e", received.append)
        assert bus.publish("e", 7) == 1
        assert received == [7]

    def test_unsubscribe_via_return(self) -> None:
        bus = EventBus()
        got = []
        unsub = bus.subscribe("e", got.append)
        unsub()
        assert bus.publish("e", 1) == 0

    def test_unsubscribe_method(self) -> None:
        bus = EventBus()
        handler = lambda p: None  # noqa: E731
        bus.subscribe("e", handler)
        assert bus.unsubscribe("e", handler) is True
        assert bus.unsubscribe("e", handler) is False

    def test_once(self) -> None:
        bus = EventBus()
        count = []
        bus.once("e", lambda p: count.append(1))
        bus.publish("e")
        bus.publish("e")
        assert len(count) == 1

    def test_handler_isolation(self) -> None:
        bus = EventBus()
        ok = []
        bus.subscribe("e", lambda p: (_ for _ in ()).throw(ValueError("boom")))
        bus.subscribe("e", lambda p: ok.append(1))
        # 第一个抛异常不影响第二个；publish 返回成功数。
        assert bus.publish("e") == 1
        assert ok == [1]

    def test_handler_count_and_clear(self) -> None:
        bus = EventBus()
        bus.subscribe("a", lambda p: None)
        bus.subscribe("a", lambda p: None)
        assert bus.handler_count("a") == 2
        bus.clear("a")
        assert bus.handler_count("a") == 0

    def test_clear_all(self) -> None:
        bus = EventBus()
        bus.subscribe("a", lambda p: None)
        bus.subscribe("b", lambda p: None)
        bus.clear()
        assert bus.handler_count("a") == 0 and bus.handler_count("b") == 0

    def test_events_constants(self) -> None:
        assert Events.APP_STARTED == "app.started"


class TestCLI:
    def test_build_parser(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["backup", "--note", "x"])
        assert args.command == "backup" and args.note == "x"

    def test_cmd_version(self) -> None:
        out = []
        assert cmd_version(None, out=out.append) == 0
        assert "0.8.0" in out[0]

    def test_main_version(self) -> None:
        assert main(["version"]) == 0

    def test_main_no_command(self) -> None:
        assert main([]) == 0

    def test_version_flag(self) -> None:
        with pytest.raises(SystemExit) as exc:
            main(["--version"])
        assert exc.value.code == 0

    def test_cmd_init(self, app) -> None:
        out = []
        rc = cmd_init(None, app=app, out=out.append)
        assert rc == 0 and "初始化完成" in out[0]

    def test_cmd_doctor(self, app) -> None:
        out = []
        rc = cmd_doctor(None, app=app, out=out.append)
        assert rc in (0, 1) and "健康状态" in out[0]

    def test_cmd_backup(self, app) -> None:
        import argparse

        out = []
        rc = cmd_backup(argparse.Namespace(note="测试"), app=app, out=out.append)
        assert rc == 0 and "备份完成" in out[0]

    def test_cmd_check_update(self) -> None:
        import argparse

        from apex_main.cli import cmd_check_update

        out = []
        rc = cmd_check_update(argparse.Namespace(latest="1.0.0"), out=out.append)
        assert rc == 0 and any("最新" in line for line in out)
