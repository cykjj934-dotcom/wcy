"""apex-achievements 自定义异常类。"""

from __future__ import annotations


class AchievementError(Exception):
    """成就子系统异常基类。"""


class AchievementNotFoundError(AchievementError):
    """成就不存在。"""


class InvalidConditionError(AchievementError):
    """成就解锁条件配置非法。"""
