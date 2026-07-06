"""API 审计测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_logger import APIAuditor, reset_logging, start_timer


@pytest.fixture(autouse=True)
def _reset():
    reset_logging()
    yield
    reset_logging()


def test_record_basic(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    rec = auditor.record(
        model="deepseek-reasoner",
        tokens_in=100,
        tokens_out=50,
        reasoning_tokens=200,
        cost=0.012,
    )
    assert rec.total_tokens == 350
    assert (tmp_path / "api_audit.jsonl").exists()


def test_audit_log_persisted_and_readback(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    auditor.record(model="m1", tokens_in=10, cost=0.001)
    auditor.record(model="m2", tokens_in=20, cost=0.002, success=False, error="timeout")
    records = auditor.read_all()
    assert len(records) == 2
    assert records[1].success is False


def test_request_content_redacted(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    rec = auditor.record(
        model="m",
        request_content="prompt with sk-secretkey123456 and answer 42",
    )
    assert "sk-secretkey123456" not in rec.request_summary
    content = (tmp_path / "api_audit.jsonl").read_text(encoding="utf-8")
    assert "sk-secretkey123456" not in content


def test_summary_aggregation(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    auditor.record(model="m", tokens_in=10, tokens_out=5, cost=0.01)
    auditor.record(model="m", tokens_in=20, tokens_out=10, cost=0.02, success=False, error="x")
    s = auditor.summary()
    assert s["total_calls"] == 2
    assert s["total_tokens"] == 45
    assert s["total_cost"] == pytest.approx(0.03)
    assert s["success_rate"] == pytest.approx(0.5)


def test_summary_empty(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    s = auditor.summary()
    assert s["total_calls"] == 0
    assert s["success_rate"] == 1.0


def test_start_timer(tmp_path: Path) -> None:
    timer = start_timer()
    sum(range(1000))
    assert timer.elapsed_ms() >= 0


def test_long_summary_truncated(tmp_path: Path) -> None:
    auditor = APIAuditor(audit_dir=tmp_path)
    rec = auditor.record(model="m", request_content="x" * 500)
    assert rec.request_summary.endswith("…")
    assert len(rec.request_summary) <= 201
