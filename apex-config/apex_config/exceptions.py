"""apex-config 自定义异常类。

所有异常继承自 :class:`ConfigError`，方便调用方统一捕获。
错误信息遵循「问题原因 + 修复建议」的友好格式。
"""

from __future__ import annotations


class ConfigError(Exception):
    """配置子系统的异常基类。"""


class ConfigLoadError(ConfigError):
    """配置文件读取或解析失败。"""


class ConfigValidationError(ConfigError):
    """配置字段校验失败（类型错误、取值越界等）。"""


class ConfigFieldNotHotUpdatableError(ConfigError):
    """尝试热更新一个不在白名单中的字段。"""


class BudgetExceededError(ConfigError):
    """API 预算超支（今日或本月）。"""


class EnvironmentError_(ConfigError):
    """运行环境不完整（目录无法创建、权限不足等）。"""
