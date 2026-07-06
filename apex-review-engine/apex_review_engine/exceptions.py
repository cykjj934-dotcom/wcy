"""apex-review-engine 自定义异常。

所有异常继承 :class:`ReviewEngineError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class ReviewEngineError(Exception):
    """apex-review-engine 的异常基类。"""


class InvalidPeriodError(ReviewEngineError):
    """非法的复盘周期（如月份/季度越界）。"""


class ReviewNotFoundError(ReviewEngineError):
    """请求的复盘记录不存在。"""
