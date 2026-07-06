"""apex-streak 自定义异常类。"""

from __future__ import annotations


class StreakError(Exception):
    """连胜子系统异常基类。"""


class ProtectionError(StreakError):
    """连胜保护操作失败（次数用尽、XP 不足等）。"""
