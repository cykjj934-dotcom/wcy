"""apex-logger 过滤器与异常类测试。"""

from __future__ import annotations

import logging

import pytest

from apex_logger import (
    AuditError,
    LoggerError,
    LogSetupError,
    SensitiveFilter,
)
from apex_logger.filters import REDACTED


def _make_record(message: str, *args: object) -> logging.LogRecord:
    return logging.LogRecord(
        name="apex",
        level=logging.INFO,
        pathname=__file__,
        lineno=0,
        msg=message,
        args=args,
        exc_info=None,
    )


# --- SensitiveFilter 初始化 -------------------------------------------------

def test_filter_default_no_keywords() -> None:
    f = SensitiveFilter()
    assert f._keywords == set()


def test_filter_extra_keywords_stored() -> None:
    f = SensitiveFilter(extra_keywords=["42", "secret"])
    assert f._keywords == {"42", "secret"}


def test_filter_none_keywords_is_empty() -> None:
    f = SensitiveFilter(extra_keywords=None)
    assert f._keywords == set()


# --- redact 脱敏逻辑 --------------------------------------------------------

def test_redact_sk_key() -> None:
    f = SensitiveFilter()
    assert "sk-***REDACTED***" in f.redact("key sk-abcdefgh1234 leaked")


def test_redact_bearer_token() -> None:
    f = SensitiveFilter()
    out = f.redact("Authorization: Bearer abcdef12345678")
    assert "***REDACTED***" in out
    assert "abcdef12345678" not in out


def test_redact_api_key() -> None:
    f = SensitiveFilter()
    out = f.redact('api_key="abcdef123456"')
    assert "***REDACTED***" in out


def test_redact_password() -> None:
    f = SensitiveFilter()
    out = f.redact('password: "hunter2"')
    assert "***REDACTED***" in out
    assert "hunter2" not in out


def test_redact_email() -> None:
    f = SensitiveFilter()
    assert "***EMAIL***" in f.redact("contact a.b@example.com")


def test_redact_phone() -> None:
    f = SensitiveFilter()
    assert "***PHONE***" in f.redact("call 13912345678 now")


def test_redact_custom_keyword() -> None:
    f = SensitiveFilter(extra_keywords=["42"])
    assert "42" not in f.redact("the answer is 42")


def test_add_keyword_ignores_empty() -> None:
    f = SensitiveFilter()
    f.add_keyword("")
    assert f._keywords == set()


# --- filter 钩子：保留日志 + 原地脱敏 --------------------------------------

def test_filter_returns_true_keeps_record() -> None:
    f = SensitiveFilter()
    rec = _make_record("key sk-abcdefgh12345678 done")
    assert f.filter(rec) is True


def test_filter_redacts_record_in_place() -> None:
    f = SensitiveFilter()
    rec = _make_record("key sk-abcdefgh12345678 done")
    f.filter(rec)
    assert "sk-abcdefgh12345678" not in rec.getMessage()
    assert REDACTED in rec.getMessage()
    assert rec.args is None


def test_filter_redacts_args_via_format() -> None:
    f = SensitiveFilter()
    rec = _make_record("user email %s", "a.b@example.com")
    f.filter(rec)
    assert "a.b@example.com" not in rec.getMessage()
    assert "***EMAIL***" in rec.getMessage()


# --- exceptions smoke -------------------------------------------------------

def test_logger_error_base() -> None:
    assert issubclass(LoggerError, Exception)


def test_logger_subclasses() -> None:
    assert issubclass(LogSetupError, LoggerError)
    assert issubclass(AuditError, LoggerError)


def test_log_setup_error_raisable() -> None:
    with pytest.raises(LogSetupError):
        raise LogSetupError("dir not writable")
    with pytest.raises(LoggerError):
        raise LogSetupError("dir not writable")


def test_audit_error_raisable() -> None:
    with pytest.raises(AuditError):
        raise AuditError("write failed")
    with pytest.raises(LoggerError):
        raise AuditError("write failed")
