"""apex-io 自定义异常。

所有异常继承 :class:`IOError_`（避免与内置 ``IOError`` 混淆，对外名 ``ApexIOError``），
禁止裸 ``raise Exception``。错误信息均含原因与修复建议。
"""

from __future__ import annotations


class ApexIOError(Exception):
    """apex-io 的异常基类。"""


class UnsupportedFormatError(ApexIOError):
    """请求了不支持的导入/导出格式。"""


class ExportError(ApexIOError):
    """导出失败。"""


class ImportError_(ApexIOError):
    """导入失败。"""


class OptionalDependencyError(ApexIOError):
    """缺少可选依赖（如 openpyxl）。"""


class DecryptError(ApexIOError):
    """加密的 .apex 文件解密失败（密钥不匹配或文件损坏）。"""
