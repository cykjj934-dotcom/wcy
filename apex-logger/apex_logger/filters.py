"""敏感信息过滤。

通过正则把日志消息中的 API Key、Bearer Token、邮箱等敏感信息脱敏，
并支持运行时注册自定义敏感词（如用户答案）。作为 ``logging.Filter``
挂在所有 handler 上，确保控制台与文件输出都被过滤。
"""

from __future__ import annotations

import logging
import re
from typing import Iterable

# 内置脱敏规则：(编译后的正则, 替换函数)
_BUILTIN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # OpenAI/DeepSeek 风格密钥 sk-xxxx
    (re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), "sk-***REDACTED***"),
    # Authorization: Bearer xxxxx
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1***REDACTED***"),
    # api_key=xxx / "api_key": "xxx" / apikey: xxx
    (
        re.compile(r"(?i)(api[_-]?key\"?\s*[:=]\s*\"?)[A-Za-z0-9._\-]{6,}"),
        r"\1***REDACTED***",
    ),
    # password=xxx / "password": "xxx"
    (
        re.compile(r"(?i)(password\"?\s*[:=]\s*\"?)[^\s\"',]{3,}"),
        r"\1***REDACTED***",
    ),
    # 邮箱
    (
        re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
        "***EMAIL***",
    ),
    # 中国大陆手机号
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "***PHONE***"),
]

REDACTED = "***REDACTED***"


class SensitiveFilter(logging.Filter):
    """脱敏过滤器：对日志消息与参数做敏感信息替换。

    Examples:
        >>> import logging
        >>> f = SensitiveFilter(extra_keywords=["42"])
        >>> rec = logging.LogRecord("x", logging.INFO, "", 0, "key sk-abcdefgh1234", None, None)
        >>> f.filter(rec)
        True
        >>> "REDACTED" in rec.getMessage()
        True
    """

    def __init__(self, *, extra_keywords: Iterable[str] | None = None) -> None:
        super().__init__()
        self._keywords: set[str] = set(extra_keywords or ())

    def add_keyword(self, keyword: str) -> None:
        """注册一个需要被脱敏的明文关键词（如某次的用户答案）。"""
        if keyword:
            self._keywords.add(keyword)

    def redact(self, text: str) -> str:
        """对单条文本做脱敏，返回处理后的文本。"""
        for pattern, repl in _BUILTIN_PATTERNS:
            text = pattern.sub(repl, text)
        for kw in self._keywords:
            if kw and kw in text:
                text = text.replace(kw, REDACTED)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        """logging 钩子：原地脱敏 record.msg 与 args，永远返回 True（不丢日志）。"""
        try:
            # 先把消息格式化为字符串再脱敏，避免 args 中夹带敏感信息。
            message = record.getMessage()
            record.msg = self.redact(message)
            record.args = None
        except Exception:  # pragma: no cover - 不能让日志过滤本身抛异常
            pass
        return True
