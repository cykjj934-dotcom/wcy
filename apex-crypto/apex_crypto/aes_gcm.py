"""AES-256-GCM 认证加密。

GCM 模式自带认证标签，能检测密文是否被篡改。每次加密使用随机 96-bit IV，
输出格式为 ``base64( iv(12) || ciphertext || tag(16) )``（cryptography 的
AESGCM 把 tag 附在密文末尾）。
"""

from __future__ import annotations

import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .exceptions import DecryptionError, EncryptionError
from .key_derivation import derive_key

# GCM 推荐 96-bit（12 字节）IV。
IV_LENGTH = 12


def encrypt_bytes(plaintext: bytes, key: bytes, *, associated_data: bytes | None = None) -> bytes:
    """用 AES-256-GCM 加密字节串。

    Args:
        plaintext: 明文字节。
        key: 32 字节密钥。
        associated_data: 可选的附加认证数据（AAD），参与认证但不加密。

    Returns:
        ``iv || ciphertext+tag`` 的原始字节。

    Raises:
        EncryptionError: 密钥长度非法或底层加密失败。
    """
    if len(key) != 32:
        raise EncryptionError(
            f"密钥长度必须为 32 字节（AES-256），实际 {len(key)}。"
            f"修复建议：使用 derive_key() 生成密钥。"
        )
    try:
        iv = secrets.token_bytes(IV_LENGTH)
        aesgcm = AESGCM(key)
        ct = aesgcm.encrypt(iv, plaintext, associated_data)
        return iv + ct
    except Exception as exc:  # pragma: no cover - 防御性
        raise EncryptionError(f"加密失败：{exc}") from exc


def decrypt_bytes(blob: bytes, key: bytes, *, associated_data: bytes | None = None) -> bytes:
    """解密 :func:`encrypt_bytes` 产生的字节。

    Args:
        blob: ``iv || ciphertext+tag`` 字节。
        key: 32 字节密钥。
        associated_data: 加密时使用的 AAD（必须一致）。

    Returns:
        明文字节。

    Raises:
        DecryptionError: 认证失败（密钥错误/数据被篡改）或数据损坏。
    """
    if len(key) != 32:
        raise DecryptionError(
            f"密钥长度必须为 32 字节，实际 {len(key)}。修复建议：使用正确的设备密钥。"
        )
    if len(blob) < IV_LENGTH + 16:
        raise DecryptionError(
            "密文长度不足，可能已损坏。修复建议：从备份恢复或重新加密。"
        )
    iv, ct = blob[:IV_LENGTH], blob[IV_LENGTH:]
    try:
        aesgcm = AESGCM(key)
        return aesgcm.decrypt(iv, ct, associated_data)
    except InvalidTag as exc:
        raise DecryptionError(
            "认证失败：密钥错误或数据已被篡改。\n"
            "修复建议：确认使用了正确的设备/导入密钥；若数据损坏请从备份恢复。"
        ) from exc
    except Exception as exc:  # pragma: no cover
        raise DecryptionError(f"解密失败：{exc}") from exc


def encrypt_string(plaintext: str, key: bytes | None = None) -> str:
    """加密字符串，返回 base64 文本（便于存数据库/JSON）。

    Args:
        plaintext: 明文字符串。
        key: 可选密钥；缺省使用设备派生密钥。

    Returns:
        base64 编码的密文字符串。

    Examples:
        >>> from apex_crypto.key_derivation import derive_key
        >>> k = derive_key(fingerprint="demo")
        >>> token = encrypt_string("hello", k)
        >>> decrypt_string(token, k)
        'hello'
    """
    k = key if key is not None else derive_key()
    blob = encrypt_bytes(plaintext.encode("utf-8"), k)
    return base64.b64encode(blob).decode("ascii")


def decrypt_string(token: str, key: bytes | None = None) -> str:
    """解密 :func:`encrypt_string` 产生的 base64 文本。

    Args:
        token: base64 密文字符串。
        key: 可选密钥；缺省使用设备派生密钥。

    Returns:
        明文字符串。

    Raises:
        DecryptionError: 数据损坏或认证失败。
    """
    k = key if key is not None else derive_key()
    try:
        blob = base64.b64decode(token.encode("ascii"))
    except Exception as exc:
        raise DecryptionError(f"base64 解码失败：{exc}。数据可能已损坏。") from exc
    return decrypt_bytes(blob, k).decode("utf-8")
