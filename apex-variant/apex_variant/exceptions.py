"""apex-variant 自定义异常。

所有异常继承 :class:`VariantError`，禁止裸 ``raise Exception``。错误信息均包含
问题原因与修复建议，便于上层友好提示。
"""

from __future__ import annotations


class VariantError(Exception):
    """apex-variant 的异常基类。"""


class GenerationError(VariantError):
    """变式题生成过程失败（AI 调用或本地兜底均无法产出）。"""


class NoValidVariantError(VariantError):
    """三重审核后没有任何变式题通过（全部被求解验证或去重淘汰）。"""


class StrategyNotFoundError(VariantError):
    """找不到与错误类型匹配的变式策略。"""


class VariantQuestionNotFoundError(VariantError):
    """请求的变式题不存在。"""
