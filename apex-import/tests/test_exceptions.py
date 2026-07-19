"""apex-import 自定义异常类 smoke 测试。"""

from __future__ import annotations

import pytest

from apex_import import (
    ImportError_,
    ImportRecordNotFoundError,
    ParseError,
    UnsupportedFormatError,
)


def test_import_error_base_is_exception() -> None:
    assert issubclass(ImportError_, Exception)


def test_subclasses_derive_from_base() -> None:
    for cls in (ParseError, UnsupportedFormatError, ImportRecordNotFoundError):
        assert issubclass(cls, ImportError_)


def test_parse_error_is_raisable() -> None:
    with pytest.raises(ParseError):
        raise ParseError("bad document")
    with pytest.raises(ImportError_):
        raise ParseError("bad document")


def test_unsupported_format_error_is_raisable() -> None:
    with pytest.raises(UnsupportedFormatError):
        raise UnsupportedFormatError(".exe")
    with pytest.raises(ImportError_):
        raise UnsupportedFormatError(".exe")


def test_import_record_not_found_error_is_raisable() -> None:
    with pytest.raises(ImportRecordNotFoundError):
        raise ImportRecordNotFoundError("id=42")
    with pytest.raises(ImportError_):
        raise ImportRecordNotFoundError("id=42")


def test_exception_carries_message() -> None:
    err = ParseError("detail message")
    assert str(err) == "detail message"
    assert isinstance(err, Exception)
