"""apex-methodology 自定义异常。

所有异常继承 :class:`MethodologyError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class MethodologyError(Exception):
    """apex-methodology 的异常基类。"""


class NoSolutionsError(MethodologyError):
    """题目没有多个解法，无法做方法对比。"""


class MethodologyNotFoundError(MethodologyError):
    """请求的方法论卡片不存在。"""


class UnknownMethodError(MethodologyError):
    """无法识别的解题方法名。"""
