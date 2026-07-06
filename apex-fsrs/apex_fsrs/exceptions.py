"""apex-fsrs 自定义异常类。"""

from __future__ import annotations


class FSRSError(Exception):
    """FSRS 子系统异常基类。"""


class InvalidRatingError(FSRSError):
    """非法的评分（必须是 Again/Hard/Good/Easy）。"""


class InvalidParametersError(FSRSError):
    """FSRS 参数非法（数量或取值错误）。"""


class OptimizationError(FSRSError):
    """参数优化失败（如样本不足）。"""
