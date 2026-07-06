"""备份恢复测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_backup import (
    BackupManager,
    RestoreError,
    preview_restore,
    restore_backup,
)
from apex_db import Database
from apex_db.crud import questions
from apex_db.models import Question


def _count_questions(db_path: Path) -> int:
    db = Database(db_path, wal_mode=False)
    try:
        return questions.count_all(db)
    finally:
        db.close()


def test_restore_recovers_data(manager: BackupManager) -> None:
    # 备份当前 20 条数据
    info = manager.create_backup(note="还原点")
    assert _count_questions(manager.db_path) == 20

    # 之后再加 5 条，把数据库改脏
    db = Database(manager.db_path, wal_mode=False)
    for i in range(5):
        questions.create(db, Question(content=f"新增 {i}", answer=""))
    db.close()
    assert _count_questions(manager.db_path) == 25

    # 恢复到备份点
    result = restore_backup(manager, info.path)
    assert result.restored_from == info.path
    assert _count_questions(manager.db_path) == 20  # 回到 20 条


def test_restore_creates_safety_backup(manager: BackupManager) -> None:
    info = manager.create_backup()
    before = len(manager.list_backups())
    result = restore_backup(manager, info.path, safety_backup=True)
    assert result.safety_backup_path is not None
    assert Path(result.safety_backup_path).exists()
    # 多了一个安全备份
    assert len(manager.list_backups()) == before + 1


def test_restore_without_safety_backup(manager: BackupManager) -> None:
    info = manager.create_backup()
    result = restore_backup(manager, info.path, safety_backup=False)
    assert result.safety_backup_path is None


def test_preview_restore(manager: BackupManager) -> None:
    info = manager.create_backup(note="预览测试")
    meta = preview_restore(info.path)
    assert meta.note == "预览测试"
    assert meta.stats["questions"] == 20
    assert meta.created_at == info.created_at


def test_restore_corrupt_backup_rejected(manager: BackupManager) -> None:
    info = manager.create_backup()
    # 破坏文件中部的压缩数据区，确保校验和必然不匹配。
    raw = bytearray(Path(info.path).read_bytes())
    start = len(raw) // 3
    for i in range(start, start + 64):
        raw[i] ^= 0xFF
    Path(info.path).write_bytes(bytes(raw))
    with pytest.raises(RestoreError):
        restore_backup(manager, info.path)


def test_restore_continues_when_safety_backup_fails(
    manager: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    info = manager.create_backup()
    # 让恢复前的安全备份失败，恢复仍应继续，只是没有安全备份路径。
    monkeypatch.setattr(
        manager, "create_backup", lambda **_: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    result = restore_backup(manager, info.path, safety_backup=True)
    assert result.safety_backup_path is None
    assert _count_questions(manager.db_path) == 20


def test_restore_rolls_back_on_post_integrity_failure(
    manager: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    info = manager.create_backup()
    from apex_backup import restore as restore_mod

    calls = {"n": 0}

    def fake_integrity(_path) -> bool:
        calls["n"] += 1
        # 第一次（临时文件自检）通过，第二次（恢复后校验）失败 -> 触发回滚
        return calls["n"] == 1

    monkeypatch.setattr(restore_mod, "_integrity_ok", fake_integrity)
    with pytest.raises(RestoreError):
        restore_backup(manager, info.path, safety_backup=True)


def test_restore_encrypted_backup(populated_db: Path, tmp_path: Path) -> None:
    mgr = BackupManager(populated_db, backup_dir=tmp_path / "enc", encrypt=True)
    info = mgr.create_backup()
    # 改脏数据库
    db = Database(mgr.db_path, wal_mode=False)
    questions.create(db, Question(content="extra", answer=""))
    db.close()
    assert _count_questions(mgr.db_path) == 21
    restore_backup(mgr, info.path)
    assert _count_questions(mgr.db_path) == 20
