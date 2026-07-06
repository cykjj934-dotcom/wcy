"""apex-xp 自定义异常类。"""

from __future__ import annotations


class XPError(Exception):
    """XP 子系统异常基类。"""


class InvalidXPError(XPError):
    """非法的 XP 输入（如负的基础值）。"""


class InvalidLevelError(XPError):
    """非法的等级查询。"""
