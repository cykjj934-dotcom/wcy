"""apex-deepseek 自定义异常类。"""

from __future__ import annotations


class DeepSeekError(Exception):
    """DeepSeek 封装层异常基类。"""


class APIError(DeepSeekError):
    """API 返回错误（非 2xx 且不可重试，如鉴权失败）。"""


class RetryableError(DeepSeekError):
    """可重试错误（网络故障、超时、限流 429、5xx）。"""


class RateLimitError(RetryableError):
    """触发速率限制（HTTP 429）。"""


class StructuredOutputError(DeepSeekError):
    """结构化输出解析/校验失败。"""


class BudgetExceededError(DeepSeekError):
    """预算超支，调用被拦截。"""


class TransportNotAvailableError(DeepSeekError):
    """未安装 HTTP 传输依赖（httpx）。"""
