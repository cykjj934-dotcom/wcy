"""统一日志器：控制台 + 文件，按天轮转，错误单独收集。"""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from .exceptions import LogSetupError
from .filters import SensitiveFilter


def _default_log_dir() -> Path:
    """获取默认日志目录：优先读 APEX_DATA_DIR 环境变量，否则用 ~/.apex/logs。

    同时支持项目内本地运行（检测到项目结构时优先用项目目录下的 .apex-data）。
    """
    env_dir = os.environ.get("APEX_DATA_DIR")
    if env_dir:
        return Path(env_dir) / "logs"
    # 检测是否在项目目录内运行（有 apex-* 模块）
    cwd = Path.cwd()
    if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
        return cwd / ".apex-data" / "logs"
    return Path.home() / ".apex" / "logs"


_DEFAULT_LOG_DIR = _default_log_dir()
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 全局共享的脱敏过滤器，便于运行时 add_keyword。
_sensitive_filter = SensitiveFilter()
_configured_roots: set[str] = set()


def get_sensitive_filter() -> SensitiveFilter:
    """返回全局脱敏过滤器，可用于注册临时敏感词。"""
    return _sensitive_filter


def setup_logging(
    *,
    log_dir: Path | None = None,
    level: int | str = logging.INFO,
    console: bool = True,
    backup_days: int = 30,
    root_name: str = "apex",
) -> logging.Logger:
    """配置并返回根日志器（幂等：重复调用不会重复挂 handler）。

    会创建三类输出：
    - 控制台（可关闭）
    - ``apex.log``：全量日志，按天轮转，保留 ``backup_days`` 天
    - ``errors.log``：仅 ERROR/CRITICAL，方便排查

    Args:
        log_dir: 日志目录，默认 ``~/.apex/logs``。
        level: 日志级别（int 或名称字符串）。
        console: 是否输出到控制台。
        backup_days: 文件日志保留天数。
        root_name: 日志器命名空间根。

    Returns:
        配置好的根日志器。

    Raises:
        LogSetupError: 日志目录无法创建/写入。
    """
    directory = Path(log_dir) if log_dir else _DEFAULT_LOG_DIR
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LogSetupError(
            f"无法创建日志目录 {directory}：{exc}。\n修复建议：检查权限或更换 log_dir。"
        ) from exc

    logger = logging.getLogger(root_name)
    logger.setLevel(_coerce_level(level))
    logger.propagate = False

    # 幂等：先清掉同名 root 之前挂的 handler，避免重复输出。
    if root_name in _configured_roots:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    if console:
        console_handler = logging.StreamHandler(stream=sys.stderr)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(_sensitive_filter)
        logger.addHandler(console_handler)

    file_handler = TimedRotatingFileHandler(
        directory / "apex.log",
        when="midnight",
        backupCount=backup_days,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(_sensitive_filter)
    logger.addHandler(file_handler)

    error_handler = TimedRotatingFileHandler(
        directory / "errors.log",
        when="midnight",
        backupCount=backup_days,
        encoding="utf-8",
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    error_handler.addFilter(_sensitive_filter)
    logger.addHandler(error_handler)

    _configured_roots.add(root_name)
    return logger


def get_logger(name: str = "apex", *, log_dir: Path | None = None) -> logging.Logger:
    """获取一个子日志器（自动确保根日志器已配置）。

    Args:
        name: 日志器名称，建议用模块名。``apex`` 或 ``apex.xxx`` 形式。
        log_dir: 首次配置时的日志目录。

    Returns:
        命名日志器，输出会汇聚到 ``apex`` 根的 handler。
    """
    root = name.split(".", 1)[0] if name else "apex"
    if root not in _configured_roots:
        setup_logging(log_dir=log_dir, root_name=root)
    return logging.getLogger(name)


def reset_logging() -> None:
    """移除所有已配置 handler（测试隔离用）。"""
    for root_name in list(_configured_roots):
        logger = logging.getLogger(root_name)
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
    _configured_roots.clear()


def _coerce_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    resolved = logging.getLevelName(level.upper())
    if isinstance(resolved, int):
        return resolved
    raise LogSetupError(
        f"未知日志级别：{level!r}。修复建议：使用 DEBUG/INFO/WARNING/ERROR/CRITICAL。"
    )
