"""apex-logger 日志器、过滤器、性能工具测试。"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from apex_logger import (
    SensitiveFilter,
    get_logger,
    measure,
    reset_logging,
    setup_logging,
    timed,
    track_memory,
)
from apex_logger.logger import _coerce_level


@pytest.fixture(autouse=True)
def _reset():
    reset_logging()
    yield
    reset_logging()


def test_setup_creates_log_files(tmp_path: Path) -> None:
    log = setup_logging(log_dir=tmp_path, root_name="apex")
    log.info("hello")
    log.error("boom")
    for handler in log.handlers:
        handler.flush()
    assert (tmp_path / "apex.log").exists()
    assert (tmp_path / "errors.log").exists()
    assert "boom" in (tmp_path / "errors.log").read_text(encoding="utf-8")


def test_error_log_excludes_info(tmp_path: Path) -> None:
    log = setup_logging(log_dir=tmp_path, root_name="apex")
    log.info("just-info")
    for handler in log.handlers:
        handler.flush()
    assert "just-info" not in (tmp_path / "errors.log").read_text(encoding="utf-8")


def test_setup_idempotent_no_duplicate_handlers(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, root_name="apex")
    log = setup_logging(log_dir=tmp_path, root_name="apex")
    # 三个 handler：console + apex.log + errors.log
    assert len(log.handlers) == 3


def test_get_logger_autoconfigures(tmp_path: Path) -> None:
    log = get_logger("apex.sub", log_dir=tmp_path)
    log.info("x")
    assert (tmp_path / "apex.log").exists()


def test_sensitive_info_filtered_in_file(tmp_path: Path) -> None:
    log = setup_logging(log_dir=tmp_path, root_name="apex")
    log.info("calling with key sk-abcdefgh12345678 done")
    for handler in log.handlers:
        handler.flush()
    content = (tmp_path / "apex.log").read_text(encoding="utf-8")
    assert "sk-abcdefgh12345678" not in content
    assert "REDACTED" in content


def test_filter_redacts_email_and_phone() -> None:
    f = SensitiveFilter()
    assert "***EMAIL***" in f.redact("contact me at a.b@example.com")
    assert "***PHONE***" in f.redact("call 13912345678 now")


def test_filter_custom_keyword() -> None:
    f = SensitiveFilter()
    f.add_keyword("42")
    assert "42" not in f.redact("the answer is 42")


def test_coerce_level() -> None:
    assert _coerce_level("debug") == logging.DEBUG
    assert _coerce_level(logging.WARNING) == logging.WARNING
    with pytest.raises(Exception):
        _coerce_level("NOPE")


def test_timed_decorator_no_parens(tmp_path: Path) -> None:
    get_logger("apex.performance", log_dir=tmp_path)

    @timed
    def add(a: int, b: int) -> int:
        return a + b

    assert add(2, 3) == 5


def test_timed_decorator_with_label(tmp_path: Path) -> None:
    get_logger("apex.performance", log_dir=tmp_path)

    @timed(label="custom-op")
    def mul(a: int, b: int) -> int:
        return a * b

    assert mul(3, 4) == 12
    for handler in logging.getLogger("apex").handlers:
        handler.flush()
    assert "custom-op" in (tmp_path / "apex.log").read_text(encoding="utf-8")


def test_measure_context(tmp_path: Path) -> None:
    get_logger("apex.performance", log_dir=tmp_path)
    with measure("block"):
        sum(range(1000))
    for handler in logging.getLogger("apex").handlers:
        handler.flush()
    assert "block" in (tmp_path / "apex.log").read_text(encoding="utf-8")


def test_track_memory(tmp_path: Path) -> None:
    get_logger("apex.performance", log_dir=tmp_path)
    with track_memory("alloc"):
        _ = [0] * 10000
    for handler in logging.getLogger("apex").handlers:
        handler.flush()
    assert "alloc" in (tmp_path / "apex.log").read_text(encoding="utf-8")
