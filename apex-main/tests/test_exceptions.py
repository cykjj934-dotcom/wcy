"""apex-main 自定义异常类 smoke 测试。"""

from __future__ import annotations

import pytest

from apex_main import (
    AppError,
    InitializationError,
    InvalidVersionError,
    MigrationError,
)


def test_app_error_base_is_exception() -> None:
    assert issubclass(AppError, Exception)


def test_subclasses_derive_from_app_error() -> None:
    for cls in (InitializationError, MigrationError, InvalidVersionError):
        assert issubclass(cls, AppError)


def test_initialization_error_raisable() -> None:
    with pytest.raises(InitializationError):
        raise InitializationError("config missing")
    with pytest.raises(AppError):
        raise InitializationError("config missing")


def test_migration_error_raisable() -> None:
    with pytest.raises(MigrationError):
        raise MigrationError("rollback attempted")
    with pytest.raises(AppError):
        raise MigrationError("rollback attempted")


def test_invalid_version_error_raisable() -> None:
    with pytest.raises(InvalidVersionError):
        raise InvalidVersionError("vX.Y")
    with pytest.raises(AppError):
        raise InvalidVersionError("vX.Y")


def test_exception_carries_message() -> None:
    err = InvalidVersionError("bad")
    assert str(err) == "bad"
    assert isinstance(err, Exception)
