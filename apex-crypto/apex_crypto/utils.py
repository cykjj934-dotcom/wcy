"""密钥管理系统与通用工具。

提供：
- 安全随机数/Token 生成（secrets 模块）
- 密钥文件（``.apexkey``）的导出/导入（口令保护）
- 密钥验证与「加密健康检查」
- 密钥重置（会丢失已加密数据）
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import tempfile
from pathlib import Path
from typing import Any

from .aes_gcm import decrypt_bytes, decrypt_string, encrypt_bytes, encrypt_string
from .exceptions import KeyFileError
from .hashing import sha256_hex
from .key_derivation import derive_key, derive_key_from_password, fingerprint_digest

KEY_FILE_VERSION = 1
KEY_FILE_SUFFIX = ".apexkey"
# 验证用的固定明文：用密钥加密它，导入后再解密比对即可验证密钥正确性。
_VERIFY_TOKEN = "apex-key-verification-token"


def generate_token(n_bytes: int = 32) -> str:
    """生成 URL 安全的随机 Token。

    Args:
        n_bytes: 随机字节数，默认 32。

    Returns:
        URL 安全的 base64 字符串。
    """
    return secrets.token_urlsafe(n_bytes)


def generate_salt(n_bytes: int = 16) -> bytes:
    """生成随机盐。"""
    return secrets.token_bytes(n_bytes)


def export_key_file(
    path: Path | str,
    password: str,
    *,
    key: bytes | None = None,
) -> Path:
    """把设备密钥导出为口令保护的 ``.apexkey`` 文件。

    密钥本身用「口令 + 随机盐」派生的密钥加密，因此即便文件泄露，
    没有备份口令也无法还原设备密钥。

    Args:
        path: 导出目标路径（建议以 ``.apexkey`` 结尾）。
        password: 备份口令（导入时需要）。
        key: 要导出的密钥，缺省导出当前设备派生密钥。

    Returns:
        实际写入的文件路径。

    Raises:
        KeyFileError: 口令为空或写入失败。
    """
    if not password:
        raise KeyFileError("备份口令不能为空。修复建议：设置一个你能记住的备份密码。")
    device_key = key if key is not None else derive_key()
    salt = generate_salt()
    wrap_key = derive_key_from_password(password, salt)
    wrapped = encrypt_bytes(device_key, wrap_key)

    payload: dict[str, Any] = {
        "version": KEY_FILE_VERSION,
        "salt": base64.b64encode(salt).decode("ascii"),
        "wrapped_key": base64.b64encode(wrapped).decode("ascii"),
        "fingerprint_digest": fingerprint_digest(),
        "verify": encrypt_string(_VERIFY_TOKEN, device_key),
    }
    target = Path(path)
    if target.suffix != KEY_FILE_SUFFIX:
        target = target.with_suffix(KEY_FILE_SUFFIX)
    _atomic_write_text(target, json.dumps(payload, ensure_ascii=False, indent=2))
    return target


def import_key_file(path: Path | str, password: str) -> bytes:
    """从 ``.apexkey`` 文件导入设备密钥。

    Args:
        path: 密钥文件路径。
        password: 导出时设置的备份口令。

    Returns:
        还原出的 32 字节设备密钥。

    Raises:
        KeyFileError: 文件缺失/损坏、口令错误。
    """
    p = Path(path)
    if not p.exists():
        raise KeyFileError(f"密钥文件不存在：{p}。修复建议：确认备份文件路径。")
    try:
        payload = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise KeyFileError(f"密钥文件无法解析：{exc}。文件可能已损坏。") from exc

    try:
        salt = base64.b64decode(payload["salt"])
        wrapped = base64.b64decode(payload["wrapped_key"])
    except (KeyError, ValueError) as exc:
        raise KeyFileError(f"密钥文件格式不正确：{exc}") from exc

    wrap_key = derive_key_from_password(password, salt)
    try:
        device_key = decrypt_bytes(wrapped, wrap_key)
    except Exception as exc:
        raise KeyFileError(
            "导入失败：备份口令错误或文件已损坏。\n修复建议：检查口令是否正确。"
        ) from exc

    # 用还原出的密钥验证 verify token，进一步确认密钥正确。
    verify_blob = payload.get("verify")
    if verify_blob:
        try:
            if decrypt_string(verify_blob, device_key) != _VERIFY_TOKEN:
                raise KeyFileError("密钥校验未通过：还原出的密钥不正确。")
        except KeyFileError:
            raise
        except Exception as exc:
            raise KeyFileError(f"密钥校验失败：{exc}") from exc
    return device_key


def verify_key(key: bytes, sample_ciphertext: str) -> bool:
    """验证某个密钥能否正确解密给定密文。

    Args:
        key: 待验证密钥。
        sample_ciphertext: 由 :func:`encrypt_string` 产生的密文样本。

    Returns:
        能正确解密返回 True，否则 False。
    """
    try:
        decrypt_string(sample_ciphertext, key)
        return True
    except Exception:
        return False


def encryption_health_check(
    samples: dict[str, str],
    *,
    key: bytes | None = None,
) -> dict[str, bool]:
    """加密健康检查：验证一批密文能否用当前密钥正常解密。

    Args:
        samples: ``{标识: 密文}`` 映射（密文来自 ``encrypt_string``）。
        key: 待验证密钥，缺省用设备派生密钥。

    Returns:
        ``{标识: 是否可解密}`` 映射，便于 UI 显示哪些数据有问题。
    """
    k = key if key is not None else derive_key()
    return {name: verify_key(k, ct) for name, ct in samples.items()}


def reset_key_marker(data_dir: Path | str) -> Path:
    """写入「密钥已重置」标记并清除缓存密钥。

    重置意味着旧的加密数据将无法解密（数据丢失）。本函数只负责清理
    本地密钥缓存与写入标记，是否真正删除加密数据由上层决定。

    Args:
        data_dir: 数据根目录。

    Returns:
        重置标记文件路径。
    """
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)
    cached = d / "device.key"
    if cached.exists():
        cached.unlink()
    marker = d / ".key_reset"
    marker.write_text(
        json.dumps({"reset": True, "fingerprint": fingerprint_digest()}),
        encoding="utf-8",
    )
    return marker


def make_verification_sample(key: bytes | None = None) -> str:
    """生成一份用于后续验证密钥的密文样本。"""
    k = key if key is not None else derive_key()
    return encrypt_string(_VERIFY_TOKEN, k)


def content_id(data: bytes | str) -> str:
    """基于内容生成稳定 ID（SHA256 前 16 位），可用于去重。"""
    return sha256_hex(data)[:16]


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
