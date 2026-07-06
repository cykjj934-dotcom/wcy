"""apex-review-scheduler 自定义异常类。"""

from __future__ import annotations


class SchedulerError(Exception):
    """复习调度器异常基类。"""


class InvalidModeError(SchedulerError):
    """未知的复习模式。"""


class InvalidLimitError(SchedulerError):
    """非法的复习量限制配置。"""
