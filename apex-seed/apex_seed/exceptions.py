"""apex-seed 自定义异常类。"""

from __future__ import annotations


class SeedError(Exception):
    """种子数据子系统异常基类。"""


class InitializationError(SeedError):
    """初始化流程失败。"""


class ResourcePackError(SeedError):
    """资源包读写失败。"""


class ResourcePackSignatureError(ResourcePackError):
    """资源包签名验证失败（可能是恶意包或被篡改）。"""
