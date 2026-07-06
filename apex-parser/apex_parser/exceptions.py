"""apex-parser 自定义异常类。"""

from __future__ import annotations


class ParserError(Exception):
    """解析器异常基类。"""


class AIParseError(ParserError):
    """AI 解析失败。"""


class LocalParseError(ParserError):
    """本地兜底解析失败。"""


class ValidationError(ParserError):
    """解析结果校验失败。"""
