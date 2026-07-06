"""apex-backup 自定义异常类。"""

from __future__ import annotations


class BackupError(Exception):
    """备份子系统异常基类。"""


class BackupCreateError(BackupError):
    """创建备份失败。"""


class BackupVerifyError(BackupError):
    """备份完整性校验失败（校验和不匹配或格式损坏）。"""


class RestoreError(BackupError):
    """恢复失败。"""


class InsufficientSpaceError(BackupError):
    """磁盘空间不足，无法安全备份。"""


class BackupNotFoundError(BackupError):
    """指定的备份文件不存在。"""


class BackupCancelledError(BackupError):
    """备份/恢复操作被用户取消。"""
