"""apex-premium 自定义异常类。"""

from __future__ import annotations


class PremiumError(Exception):
    """好题典藏子系统异常基类。"""


class NotPremiumError(PremiumError):
    """题目不是好题。"""


class AnalysisNotFoundError(PremiumError):
    """好题尚无深度分析。"""


class ExportError(PremiumError):
    """导出失败。"""
