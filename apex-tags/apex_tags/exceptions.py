"""apex-tags 自定义异常类。"""

from __future__ import annotations


class TagError(Exception):
    """标签子系统异常基类。"""


class TagNotFoundError(TagError):
    """标签不存在。"""


class DuplicateTagError(TagError):
    """同名标签已存在。"""


class SystemTagProtectedError(TagError):
    """系统标签不可删除/重命名。"""


class InvalidFilterError(TagError):
    """非法的筛选条件。"""
