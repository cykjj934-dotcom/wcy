"""备份完整性校验与元数据读取。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from apex_crypto import sha256_hex

from .exceptions import BackupNotFoundError, BackupVerifyError
from .models import (
    DB_MEMBER,
    DB_MEMBER_ENC,
    META_MEMBER,
    BackupMetadata,
)


def read_metadata(backup_path: Path | str) -> BackupMetadata:
    """读取 .apexbackup 中的元数据。

    Args:
        backup_path: 备份文件路径。

    Returns:
        :class:`BackupMetadata`。

    Raises:
        BackupNotFoundError: 文件不存在。
        BackupVerifyError: 不是合法的 apexbackup 容器或元数据缺失。
    """
    path = Path(backup_path)
    if not path.exists():
        raise BackupNotFoundError(f"备份文件不存在：{path}。")
    try:
        with zipfile.ZipFile(path, "r") as zf:
            with zf.open(META_MEMBER) as handle:
                data = json.loads(handle.read().decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        raise BackupVerifyError(
            f"无法读取备份元数据：{path}（{exc}）。文件可能已损坏。"
        ) from exc
    return BackupMetadata.from_dict(data)


def extract_db_bytes(backup_path: Path | str) -> tuple[bytes, BackupMetadata]:
    """从备份中取出数据库字节（如加密则解密），并返回元数据。

    Args:
        backup_path: 备份文件路径。

    Returns:
        ``(数据库明文字节, 元数据)``。

    Raises:
        BackupVerifyError: 容器损坏、校验和不匹配或解密失败。
    """
    path = Path(backup_path)
    meta = read_metadata(path)
    try:
        with zipfile.ZipFile(path, "r") as zf:
            member = DB_MEMBER_ENC if meta.encrypted else DB_MEMBER
            raw = zf.read(member)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise BackupVerifyError(f"备份内容缺失或损坏：{exc}") from exc

    if meta.encrypted:
        db_bytes = _decrypt(raw)
    else:
        db_bytes = raw

    actual = sha256_hex(db_bytes)
    if actual != meta.checksum_sha256:
        raise BackupVerifyError(
            "备份校验和不匹配，文件已损坏。\n"
            "修复建议：使用其他备份恢复（损坏备份会被自动跳过）。"
        )
    return db_bytes, meta


def verify_backup(backup_path: Path | str) -> bool:
    """校验备份是否完好（校验和匹配、可解密、可读）。

    Returns:
        完好返回 True，损坏/不可读返回 False（不抛异常，便于批量筛选）。
    """
    try:
        extract_db_bytes(backup_path)
        return True
    except (BackupVerifyError, BackupNotFoundError):
        return False


def _decrypt(raw: bytes) -> bytes:
    from apex_crypto import decrypt_bytes, derive_key

    try:
        return decrypt_bytes(raw, derive_key())
    except Exception as exc:
        raise BackupVerifyError(
            f"备份解密失败：{exc}。\n修复建议：确认在原设备上恢复，或导入正确的设备密钥。"
        ) from exc
