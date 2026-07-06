"""apex-db 自定义异常类。"""

from __future__ import annotations


class DatabaseError(Exception):
    """数据库子系统异常基类。"""


class ConnectionError_(DatabaseError):
    """无法连接/打开数据库。"""


class RecordNotFoundError(DatabaseError):
    """按主键/条件查询不到记录。"""


class IntegrityCheckError(DatabaseError):
    """数据库完整性校验失败（损坏）。"""


class MigrationError(DatabaseError):
    """schema 迁移失败。"""


class TransactionError(DatabaseError):
    """事务执行失败并已回滚。"""


class RepairError(DatabaseError):
    """数据库修复失败。"""
