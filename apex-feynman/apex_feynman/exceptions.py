"""apex-feynman 自定义异常。

所有异常继承 :class:`FeynmanError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class FeynmanError(Exception):
    """apex-feynman 的异常基类。"""


class VivaStateError(FeynmanError):
    """答辩流程状态不正确（如未讲解就提交追问回答，或已结束仍提交）。"""


class EmptyExplanationError(FeynmanError):
    """用户讲解为空，无法评分。"""


class RecordNotFoundError(FeynmanError):
    """请求的费曼记录不存在。"""
