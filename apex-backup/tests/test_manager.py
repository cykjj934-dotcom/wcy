"""备份管理器测试。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from apex_backup import (
    BackupCancelledError,
    BackupManager,
    InsufficientSpaceError,
    quick_backup,
    verify_backup,
)
from apex_backup.models import BACKUP_SUFFIX


def test_create_backup_atomic_and_verified(manager: BackupManager) -> None:
    info = manager.create_backup(note="测试备份")
    path = Path(info.path)
    assert path.exists()
    assert path.suffix == BACKUP_SUFFIX
    assert info.note == "测试备份"
    assert info.checksum_sha256
    assert info.stats["questions"] == 20
    # 自检通过
    assert verify_backup(path) is True
    # 没有遗留临时文件
    assert list(manager.backup_dir.glob("*.tmp")) == []


def test_backup_is_valid_zip_with_members(manager: BackupManager) -> None:
    info = manager.create_backup()
    with zipfile.ZipFile(info.path) as zf:
        names = set(zf.namelist())
    assert "data.db" in names
    assert "metadata.json" in names


def test_list_and_get_and_stats(manager: BackupManager) -> None:
    a = manager.create_backup(note="a")
    b = manager.create_backup(note="b")
    backups = manager.list_backups()
    assert len(backups) == 2
    # 倒序：最新在前
    assert backups[0].created_at >= backups[1].created_at
    got = manager.get_backup(a.filename)
    assert got.note == "a"
    stats = manager.stats()
    assert stats["count"] == 2
    assert stats["total_size_bytes"] > 0
    assert b.created_at is not None


def test_delete_and_rename(manager: BackupManager) -> None:
    info = manager.create_backup()
    renamed = manager.rename_backup(info.filename, "考前备份")
    assert renamed.exists()
    assert renamed.name == "考前备份" + BACKUP_SUFFIX
    assert manager.delete_backup(renamed.name) is True
    assert manager.list_backups() == []


def test_export_backup(manager: BackupManager, tmp_path: Path) -> None:
    info = manager.create_backup()
    dest_dir = tmp_path / "usb"
    dest_dir.mkdir()
    exported = manager.export_backup(info.filename, dest_dir)
    assert exported.exists()
    assert verify_backup(exported)


def test_encrypted_backup_roundtrip(populated_db: Path, tmp_path: Path) -> None:
    mgr = BackupManager(populated_db, backup_dir=tmp_path / "enc", encrypt=True)
    info = mgr.create_backup(note="加密备份")
    assert info.encrypted is True
    # 加密备份仍能通过校验（内部会解密后比对 SHA256）
    assert verify_backup(info.path) is True
    # zip 内应是加密成员
    with zipfile.ZipFile(info.path) as zf:
        assert "data.db.enc" in zf.namelist()
        assert "data.db" not in zf.namelist()


def test_corrupt_backup_detected(manager: BackupManager) -> None:
    info = manager.create_backup()
    # 篡改 zip 末尾字节
    raw = bytearray(Path(info.path).read_bytes())
    raw[-20] ^= 0xFF
    Path(info.path).write_bytes(bytes(raw))
    assert verify_backup(info.path) is False


def test_cleanup_keeps_recent(populated_db: Path, tmp_path: Path) -> None:
    mgr = BackupManager(populated_db, backup_dir=tmp_path / "bk", keep_days=0, keep_count=2)
    infos = [mgr.create_backup(note=str(i)) for i in range(5)]
    assert len(infos) == 5
    removed = mgr.cleanup()
    # keep_count=2 保留 2 个，keep_days=0 让其余全部过期 -> 删 3 个
    assert removed == 3
    assert len(mgr.list_backups()) == 2


def test_insufficient_space_raises(manager: BackupManager, monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    class _Usage:
        free = 1  # 几乎没有空间

    monkeypatch.setattr(shutil, "disk_usage", lambda _p: _Usage())
    manager.auto_cleanup_on_low_space = False
    with pytest.raises(InsufficientSpaceError):
        manager.create_backup()


def test_cancel_during_backup(manager: BackupManager) -> None:
    with pytest.raises(BackupCancelledError):
        manager.create_backup(cancel_check=lambda: True)


def test_create_backup_missing_source(tmp_path: Path) -> None:
    from apex_backup import BackupCreateError

    mgr = BackupManager(tmp_path / "nope.db", backup_dir=tmp_path / "b")
    with pytest.raises(BackupCreateError):
        mgr.create_backup()


def test_quick_backup(populated_db: Path, tmp_path: Path) -> None:
    info = quick_backup(populated_db, backup_dir=tmp_path / "q", note="快速")
    assert verify_backup(info.path)
