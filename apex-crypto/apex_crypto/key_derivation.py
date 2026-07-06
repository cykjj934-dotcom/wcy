"""设备密钥派生。

基于设备稳定信息（主机名、平台、用户、MAC 地址）+ 固定盐，使用
PBKDF2-HMAC-SHA256（10 万次迭代）派生出 256 位主密钥。
正常使用无需用户记忆密码；换设备时通过密钥文件导入恢复。
"""

from __future__ import annotations

import getpass
import hashlib
import platform
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

from .exceptions import KeyDerivationError

# PBKDF2 迭代次数；10 万次在安全性与启动延迟之间折中。
PBKDF2_ITERATIONS = 100_000
# 派生密钥长度（字节），AES-256 需要 32 字节。
KEY_LENGTH = 32
# 固定的应用级盐，与设备指纹组合。换值会使所有旧密文失效，勿随意改。
_APP_SALT = b"project-apex::device-key::v1"


def device_fingerprint() -> str:
    """收集设备稳定指纹，用于派生设备密钥。

    选用在重装软件后仍保持稳定、但跨设备不同的信息组合。
    增加 CPU 核心数和内存信息增强区分度。

    Returns:
        设备指纹字符串。
    """
    import multiprocessing
    parts = [
        platform.system(),
        platform.machine(),
        platform.version(),  # 增加内核版本，重装系统后变化
        platform.node(),
        _safe_getuser(),
        f"{uuid.getnode():012x}",
        f"cores={multiprocessing.cpu_count()}",  # 硬件区分
    ]
    return "|".join(parts)


def _safe_getuser() -> str:
    try:
        return getpass.getuser()
    except Exception:  # pragma: no cover - 取决于运行环境
        return "unknown-user"


def derive_key(
    *,
    fingerprint: str | None = None,
    salt: bytes = _APP_SALT,
    iterations: int = PBKDF2_ITERATIONS,
) -> bytes:
    """从设备指纹派生 256 位密钥。

    Args:
        fingerprint: 设备指纹；缺省时自动采集。可显式传入用于跨设备恢复。
        salt: 盐值，默认应用固定盐。
        iterations: PBKDF2 迭代次数。

    Returns:
        32 字节的对称密钥。

    Raises:
        KeyDerivationError: 底层 KDF 失败。

    Examples:
        >>> key = derive_key(fingerprint="test-device")
        >>> len(key)
        32
    """
    fp = (fingerprint if fingerprint is not None else device_fingerprint()).encode("utf-8")
    try:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_LENGTH,
            salt=salt,
            iterations=iterations,
        )
        return kdf.derive(fp)
    except Exception as exc:  # pragma: no cover - 防御性
        raise KeyDerivationError(
            f"密钥派生失败：{exc}。修复建议：确认 cryptography 库已正确安装。"
        ) from exc


def derive_key_from_password(
    password: str,
    salt: bytes,
    *,
    iterations: int = PBKDF2_ITERATIONS,
) -> bytes:
    """从用户口令 + 盐派生密钥（用于密钥文件的密码保护）。

    Args:
        password: 用户口令。
        salt: 随机盐（导出时生成并随文件保存）。
        iterations: PBKDF2 迭代次数。

    Returns:
        32 字节密钥。
    """
    if not password:
        raise KeyDerivationError("口令不能为空。修复建议：设置一个备份密码。")
    try:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=KEY_LENGTH,
            salt=salt,
            iterations=iterations,
        )
        return kdf.derive(password.encode("utf-8"))
    except Exception as exc:  # pragma: no cover
        raise KeyDerivationError(f"口令派生失败：{exc}") from exc


def fingerprint_digest(fingerprint: str | None = None) -> str:
    """返回设备指纹的 SHA256 摘要（脱敏展示用，不泄露原始信息）。"""
    fp = fingerprint if fingerprint is not None else device_fingerprint()
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()


def cache_key_path(data_dir: Path) -> Path:
    """返回派生密钥缓存文件路径（可选缓存以加速启动）。"""
    return data_dir / "device.key"
