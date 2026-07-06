"""apex-mistakes 自定义异常类。"""

from __future__ import annotations


class MistakeError(Exception):
    """错题本子系统异常基类。"""


class MistakeNotFoundError(MistakeError):
    """错题不存在（该题没有错误记录）。"""


class InvalidPracticeModeError(MistakeError):
    """未知的练习模式。"""
