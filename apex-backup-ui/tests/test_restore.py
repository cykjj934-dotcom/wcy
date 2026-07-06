"""apex-backup-ui 安全恢复测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.models import Question

from apex_backup_ui import (
    BackupUIManager,
    ConfirmationRequiredError,
    OperationType,
    SafeRestore,
    current_stats,
)


class TestRestorePlan:
    def test_plan(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        plan = SafeRestore(ui_manager).plan(v.name)
        assert plan.backup_name == v.name
        assert plan.safe  # 完整
        assert plan.backup_stats.get("题目") == 2

    def test_plan_diffs(self, ui_manager: BackupUIManager, db: Database) -> None:
        v = ui_manager.create()
        questions_crud.create(db, Question(content="题3", answer="c"))
        plan = SafeRestore(ui_manager).plan(v.name)
        # 当前 3 题，备份 2 题。
        assert plan.diffs["题目"] == (3, 2)

    def test_current_stats(self, db: Database) -> None:
        stats = current_stats(db)
        assert stats["题目"] == 2


class TestSafeRestore:
    def test_restore_requires_token(self, ui_manager: BackupUIManager) -> None:
        v = ui_manager.create()
        with pytest.raises(ConfirmationRequiredError):
            SafeRestore(ui_manager).restore(v.name)

    def test_restore_rolls_back_data(
        self, ui_manager: BackupUIManager, db: Database, db_path: Path
    ) -> None:
        v = ui_manager.create()  # 备份时 2 题
        questions_crud.create(db, Question(content="题3-恢复后消失", answer="c"))
        assert questions_crud.count_all(db) == 3

        token = ui_manager.guard.issue(OperationType.RESTORE)
        SafeRestore(ui_manager).restore(v.name, token=token)

        db.close()
        reopened = Database(db_path)
        try:
            assert questions_crud.count_all(reopened) == 2  # 回到备份点
        finally:
            reopened.close()

    def test_restore_creates_safety_backup(
        self, ui_manager: BackupUIManager, db: Database
    ) -> None:
        v = ui_manager.create()
        before = len(ui_manager.list_views())
        token = ui_manager.guard.issue(OperationType.RESTORE)
        SafeRestore(ui_manager).restore(v.name, token=token, safety_backup=True)
        # 恢复前自动创建了一个安全网备份。
        assert len(ui_manager.list_views()) > before
