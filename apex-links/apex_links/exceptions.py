"""apex-links 自定义异常类。"""

from __future__ import annotations


class LinkError(Exception):
    """链接子系统异常基类。"""


class InvalidLinkTypeError(LinkError):
    """未知的链接类型。"""


class SelfLinkError(LinkError):
    """试图把题目链接到自身。"""


class LinkNotFoundError(LinkError):
    """链接不存在。"""


class DuplicateLinkError(LinkError):
    """重复链接（相同 from/to/type 已存在）。"""
