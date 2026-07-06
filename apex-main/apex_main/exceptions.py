"""apex-main 自定义异常。

所有异常继承 :class:`AppError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class AppError(Exception):
    """apex-main 的异常基类。"""


class InitializationError(AppError):
    """应用初始化失败。"""


class MigrationError(AppError):
    """数据迁移失败（已尝试回滚）。"""


class InvalidVersionError(AppError):
    """版本号格式非法。"""
