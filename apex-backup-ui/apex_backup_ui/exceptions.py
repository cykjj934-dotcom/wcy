"""apex-backup-ui 自定义异常。

所有异常继承 :class:`BackupUIError`，禁止裸 ``raise Exception``。
"""

from __future__ import annotations


class BackupUIError(Exception):
    """apex-backup-ui 的异常基类。"""


class ConfirmationRequiredError(BackupUIError):
    """危险操作缺少有效确认令牌。"""


class BackupViewNotFoundError(BackupUIError):
    """请求的备份不存在。"""


class ImportBackupError(BackupUIError):
    """导入（上传）备份失败。"""
