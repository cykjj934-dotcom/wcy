"""apex-logger 自定义异常类。"""

from __future__ import annotations


class LoggerError(Exception):
    """日志子系统异常基类。"""


class LogSetupError(LoggerError):
    """日志器初始化失败（目录不可写等）。"""


class AuditError(LoggerError):
    """API 审计记录写入失败。"""
