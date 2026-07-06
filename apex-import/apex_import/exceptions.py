"""apex-import 自定义异常类。"""

from __future__ import annotations


class ImportError_(Exception):
    """导入子系统异常基类。"""


class ParseError(ImportError_):
    """文档解析失败。"""


class UnsupportedFormatError(ImportError_):
    """不支持的文件格式。"""


class ImportRecordNotFoundError(ImportError_):
    """导入历史记录不存在。"""
