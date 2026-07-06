"""apex-main 版本管理 + 数据迁移测试。"""

from __future__ import annotations

import pytest

from apex_main import (
    APP_VERSION,
    InvalidVersionError,
    MigrationError,
    MigrationRunner,
    Version,
    check_update,
    compatibility_strategy,
)


class TestVersion:
    def test_parse(self) -> None:
        v = Version.parse("1.2.3")
        assert (v.major, v.minor, v.patch) == (1, 2, 3)

    def test_str(self) -> None:
        assert str(Version.parse("2.0.5")) == "2.0.5"

    def test_invalid(self) -> None:
        with pytest.raises(InvalidVersionError):
            Version.parse("1.2")
        with pytest.raises(InvalidVersionError):
            Version.parse("abc")

    def test_ordering(self) -> None:
        assert Version.parse("1.0.0") < Version.parse("1.0.1")
        assert Version.parse("2.0.0") > Version.parse("1.9.9")

    @pytest.mark.parametrize(
        "a,b,expected",
        [
            ("1.0.0", "1.0.0", "none"),
            ("1.0.0", "1.0.1", "patch"),
            ("1.0.0", "1.1.0", "minor"),
            ("1.0.0", "2.0.0", "major"),
            ("2.0.0", "1.0.0", "downgrade"),
        ],
    )
    def test_bump_type(self, a: str, b: str, expected: str) -> None:
        assert Version.parse(a).bump_type(Version.parse(b)) == expected

    def test_app_version_valid(self) -> None:
        assert Version.parse(APP_VERSION)


class TestCompatAndUpdate:
    def test_compatibility(self) -> None:
        assert "直接升级" in compatibility_strategy("1.0.0", "1.0.1")
        assert "数据迁移" in compatibility_strategy("1.0.0", "2.0.0")
        assert "回滚" in compatibility_strategy("2.0.0", "1.0.0")

    def test_check_update_available(self) -> None:
        info = check_update("0.7.0", "0.8.0")
        assert info["available"] and info["type"] == "minor"

    def test_check_update_none(self) -> None:
        info = check_update("0.8.0", "0.8.0")
        assert not info["available"] and info["type"] == "none"


class TestMigrationRunner:
    def test_register_and_plan(self) -> None:
        runner = MigrationRunner()
        runner.register("0.7.0", "0.8.0", lambda c: None)
        runner.register("0.8.0", "0.9.0", lambda c: None)
        plan = runner.plan("0.7.0", "0.9.0")
        assert len(plan) == 2

    def test_plan_no_migration_needed(self) -> None:
        runner = MigrationRunner()
        assert runner.plan("1.0.0", "1.0.0") == []

    def test_plan_downgrade_empty(self) -> None:
        runner = MigrationRunner()
        runner.register("1.0.0", "2.0.0", lambda c: None)
        assert runner.plan("2.0.0", "1.0.0") == []

    def test_run_success(self) -> None:
        runner = MigrationRunner()
        applied = []
        runner.register("0.7.0", "0.8.0", lambda c: applied.append("a"), description="step")
        report = runner.run(None, "0.7.0", "0.8.0")
        assert report.success and report.applied == ["0.7.0→0.8.0"]
        assert applied == ["a"]

    def test_run_with_backup(self) -> None:
        runner = MigrationRunner()
        runner.register("0.7.0", "0.8.0", lambda c: None)
        report = runner.run(None, "0.7.0", "0.8.0", backup_fn=lambda: "/bk.path")
        assert report.backup_path == "/bk.path"

    def test_run_failure_rolls_back(self) -> None:
        runner = MigrationRunner()

        def boom(_c: object) -> None:
            raise ValueError("boom")

        runner.register("1.0.0", "1.1.0", boom)
        rolled = []
        report = runner.run(None, "1.0.0", "1.1.0",
                            backup_fn=lambda: "bk", rollback_fn=lambda p: rolled.append(p))
        assert not report.success and report.rolled_back and rolled == ["bk"]

    def test_run_failure_no_rollback_raises(self) -> None:
        runner = MigrationRunner()
        runner.register("1.0.0", "1.1.0", lambda c: (_ for _ in ()).throw(ValueError("x")))
        with pytest.raises(MigrationError):
            runner.run(None, "1.0.0", "1.1.0")

    def test_run_no_path_returns_empty(self) -> None:
        runner = MigrationRunner()
        report = runner.run(None, "1.0.0", "1.0.0")
        assert report.applied == [] and report.success

    def test_register_invalid_version(self) -> None:
        runner = MigrationRunner()
        with pytest.raises(InvalidVersionError):
            runner.register("bad", "1.0.0", lambda c: None)
