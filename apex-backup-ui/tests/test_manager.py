"""apex-backup-ui 备份管理 + 自动备份测试。"""

from __future__ import annotations

from pathlib import Path

import pytest


from apex_backup_ui import (
    AutoBackupConfig,
    BackupUIManager,
    BackupViewNotFoundError,
    ConfirmationRequiredError,
    ImportBackupError,
    OperationType,
    build_scheduler,
    config_from_app,
    human_size,
    next_backup_eta,
    retention_summary,
)


class TestHumanSize:
    @pytest.mark.parametrize("n,expected", [(0, "0 B"), (512, "512 B"), (1536, "1.5 KB"),
                                            (5_000_000, "4.8 MB")])
    def test_human_size(self, n: int, expected: str) -> None:
        assert human_size(n) == expected


class TestBackupManager:
    def test_create(self, ui_manager: BackupUIManager) -> None:
        view = ui_manager.create(note="手动")
        assert view.note == "手动"
        assert view.integrity_ok
        assert view.stats.get("questions") == 2
        assert view.size_bytes > 0

    def test_list_views(self, ui_manager: BackupUIManager) -> None:
        ui_manager.create(note="a")
        ui_manager.create(note="b")
        views = ui_manager.list_views()
        assert len(views) == 2
        assert all(v.integrity_ok for v in views)

    def test_get_view(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        assert ui_manager.get_view(v.name).name == v.name

    def test_get_missing(self, ui_manager: BackupUIManager) -> None:
        with pytest.raises(BackupViewNotFoundError):
            ui_manager.get_view("nope.apexbackup")

    def test_delete_requires_token(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        with pytest.raises(ConfirmationRequiredError):
            ui_manager.delete(v.name)

    def test_delete_with_token(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        token = ui_manager.guard.issue(OperationType.DELETE)
        assert ui_manager.delete(v.name, token=token)
        assert ui_manager.list_views() == []

    def test_token_one_time_use(self, ui_manager: BackupUIManager) -> None:
        v1 = ui_manager.create(note="1")
        v2 = ui_manager.create(note="2")
        token = ui_manager.guard.issue(OperationType.DELETE)
        ui_manager.delete(v1.name, token=token)
        with pytest.raises(ConfirmationRequiredError):
            ui_manager.delete(v2.name, token=token)  # 同一令牌不可复用

    def test_token_wrong_operation(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        token = ui_manager.guard.issue(OperationType.RESTORE)  # 错误操作类型
        with pytest.raises(ConfirmationRequiredError):
            ui_manager.delete(v.name, token=token)

    def test_rename(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        renamed = ui_manager.rename(v.name, "my-backup")
        assert renamed.name == "my-backup.apexbackup"

    def test_export(self, ui_manager: BackupUIManager, tmp_path: Path) -> None:
        v = ui_manager.create()
        dest = ui_manager.export(v.name, tmp_path / "exported.apexbackup")
        assert dest.exists()

    def test_import_backup(self, ui_manager: BackupUIManager, tmp_path: Path) -> None:
        v = ui_manager.create()
        exported = ui_manager.export(v.name, tmp_path / "ext.apexbackup")
        # 删除后从外部重新导入。
        token = ui_manager.guard.issue(OperationType.DELETE)
        ui_manager.delete(v.name, token=token)
        imported = ui_manager.import_backup(exported)
        assert imported.integrity_ok
        assert len(ui_manager.list_views()) == 1

    def test_import_missing(self, ui_manager: BackupUIManager, tmp_path: Path) -> None:
        with pytest.raises(ImportBackupError):
            ui_manager.import_backup(tmp_path / "nope.apexbackup")

    def test_import_corrupt(self, ui_manager: BackupUIManager, tmp_path: Path) -> None:
        bad = tmp_path / "bad.apexbackup"
        bad.write_bytes(b"not a real backup")
        with pytest.raises(ImportBackupError):
            ui_manager.import_backup(bad)


class TestAutoBackup:
    def test_config_from_app(self) -> None:
        class Cfg:
            auto_backup_enabled = True
            auto_backup_interval_hours = 12
            backup_keep_days = 15
            backup_keep_count = 5
            db_encryption = True

        cfg = config_from_app(Cfg())
        assert cfg.interval_hours == 12 and cfg.keep_days == 15 and cfg.encrypt

    def test_retention_summary(self) -> None:
        cfg = AutoBackupConfig(enabled=True, interval_hours=24, keep_count=10, keep_days=30)
        assert "每 24 小时" in retention_summary(cfg)

    def test_disabled_summary(self) -> None:
        assert "已关闭" in retention_summary(AutoBackupConfig(enabled=False))

    def test_build_scheduler(self, ui_manager: BackupUIManager) -> None:
        cfg = AutoBackupConfig(interval_hours=6)
        scheduler = build_scheduler(ui_manager, cfg)
        assert scheduler.interval.total_seconds() == 6 * 3600
        # 无历史备份 → 立即到期。
        from datetime import timedelta

        assert isinstance(next_backup_eta(scheduler), timedelta)
