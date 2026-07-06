"""apex-logger — Project Apex 日志系统。

统一日志器（控制台 + 按天轮转文件）、性能计时、API 审计与敏感信息过滤。

典型用法::

    from apex_logger import get_logger, timed

    log = get_logger("apex.demo")

    @timed
    def work() -> None:
        log.info("doing work")
"""

from __future__ import annotations

from .audit import APIAuditor, APICallRecord, start_timer
from .exceptions import AuditError, LoggerError, LogSetupError
from .filters import SensitiveFilter
from .logger import (
    get_logger,
    get_sensitive_filter,
    reset_logging,
    setup_logging,
)
from .performance import measure, timed, track_memory

__all__ = [
    "APIAuditor",
    "APICallRecord",
    "AuditError",
    "LogSetupError",
    "LoggerError",
    "SensitiveFilter",
    "get_logger",
    "get_sensitive_filter",
    "measure",
    "reset_logging",
    "setup_logging",
    "start_timer",
    "timed",
    "track_memory",
]

__version__ = "0.1.0"
