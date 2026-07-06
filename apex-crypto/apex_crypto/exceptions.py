"""apex-crypto 自定义异常类。"""

from __future__ import annotations


class CryptoError(Exception):
    """加密子系统异常基类。"""


class EncryptionError(CryptoError):
    """加密过程失败。"""


class DecryptionError(CryptoError):
    """解密失败（密钥错误、数据被篡改或损坏）。"""


class KeyDerivationError(CryptoError):
    """密钥派生失败。"""


class KeyFileError(CryptoError):
    """密钥文件导入/导出失败。"""


class IntegrityError(CryptoError):
    """完整性校验失败（哈希不匹配）。"""
