"""哈希与完整性校验工具。"""

from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

from .exceptions import IntegrityError

# 读取大文件时的分块大小。
_CHUNK_SIZE = 1024 * 1024


def sha256_hex(data: bytes | str) -> str:
    """计算 SHA256 十六进制摘要。

    Args:
        data: 字节或字符串（字符串按 UTF-8 编码）。

    Returns:
        64 字符的十六进制摘要。

    Examples:
        >>> sha256_hex("abc")
        'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
    """
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path | str) -> str:
    """流式计算文件 SHA256，避免大文件占用内存。

    Args:
        path: 文件路径。

    Returns:
        文件内容的十六进制 SHA256。

    Raises:
        IntegrityError: 文件不存在或读取失败。
    """
    p = Path(path)
    if not p.exists():
        raise IntegrityError(f"文件不存在：{p}。修复建议：确认路径正确。")
    digest = hashlib.sha256()
    try:
        with p.open("rb") as handle:
            for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
                digest.update(chunk)
    except OSError as exc:  # pragma: no cover
        raise IntegrityError(f"读取文件失败：{exc}") from exc
    return digest.hexdigest()


def verify_sha256(data: bytes | str, expected: str) -> bool:
    """校验数据 SHA256 是否匹配（常量时间比较，防时序攻击）。

    Args:
        data: 待校验数据。
        expected: 期望的十六进制摘要。

    Returns:
        匹配返回 True，否则 False。
    """
    return secrets.compare_digest(sha256_hex(data), expected.lower())


def verify_file_sha256(path: Path | str, expected: str) -> bool:
    """校验文件 SHA256 是否匹配。"""
    return secrets.compare_digest(sha256_file(path), expected.lower())


def ensure_sha256(data: bytes | str, expected: str) -> None:
    """断言数据完整性，不匹配则抛 :class:`IntegrityError`。"""
    if not verify_sha256(data, expected):
        raise IntegrityError(
            "数据完整性校验失败：SHA256 不匹配。\n"
            "修复建议：数据可能在传输/存储中损坏，请重新获取或从备份恢复。"
        )
