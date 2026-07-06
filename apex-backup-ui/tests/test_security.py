"""apex-backup-ui 安全措施测试（确认令牌/操作日志/完整性）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database

from apex_backup_ui import (
    BackupUIManager,
    ConfirmationRequiredError,
    OperationGuard,
    OperationType,
    get_operation_log,
    integrity_check,
    log_operation,
)


class TestOperationGuard:
    def test_issue_and_consume(self) -> None:
        guard = OperationGuard()
        token = guard.issue(OperationType.DELETE)
        assert guard.consume(token, OperationType.DELETE)

    def test_consume_one_time(self) -> None:
        guard = OperationGuard()
        token = guard.issue(OperationType.RESTORE)
        assert guard.consume(token, OperationType.RESTORE)
        assert not guard.consume(token, OperationType.RESTORE)

    def test_consume_wrong_operation(self) -> None:
        guard = OperationGuard()
        token = guard.issue(OperationType.DELETE)
        assert not guard.consume(token, OperationType.RESTORE)

    def test_consume_none(self) -> None:
        assert not OperationGuard().consume(None, OperationType.DELETE)

    def test_require_raises(self) -> None:
        with pytest.raises(ConfirmationRequiredError):
            OperationGuard().require(None, OperationType.CLEAR)

    def test_require_passes(self) -> None:
        guard = OperationGuard()
        token = guard.issue(OperationType.CLEAR)
        guard.require(token, OperationType.CLEAR)  # 不抛


class TestOperationType:
    def test_dangerous(self) -> None:
        assert OperationType.DELETE.is_dangerous
        assert OperationType.RESTORE.is_dangerous
        assert OperationType.CLEAR.is_dangerous

    def test_not_dangerous(self) -> None:
        assert not OperationType.BACKUP.is_dangerous
        assert not OperationType.EXPORT.is_dangerous


class TestOperationLog:
    def test_log_and_read(self, db: Database) -> None:
        log_operation(db, OperationType.BACKUP, "b1", detail="手动")
        log_operation(db, OperationType.DELETE, "b2", success=False)
        entries = get_operation_log(db)
        assert len(entries) == 2
        # 最近在前。
        assert entries[0].operation == "delete" and not entries[0].success
        assert entries[1].operation == "backup" and entries[1].detail == "手动"

    def test_empty_log(self, db: Database) -> None:
        assert get_operation_log(db) == []

    def test_log_limit(self, db: Database) -> None:
        for i in range(5):
            log_operation(db, OperationType.BACKUP, f"b{i}")
        assert len(get_operation_log(db, limit=3)) == 3


class TestIntegrityCheck:
    def test_valid_backup(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        assert integrity_check(v.path) is True

    def test_corrupt_file(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.apexbackup"
        bad.write_bytes(b"corrupt")
        assert integrity_check(bad) is False

    def test_missing_file(self, tmp_path: Path) -> None:
        assert integrity_check(tmp_path / "nope.apexbackup") is False
