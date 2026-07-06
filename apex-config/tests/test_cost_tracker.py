"""apex-config 成本追踪器测试。"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from apex_config import AppConfig, BudgetExceededError, CostTracker


def _tracker(tmp_path: Path, **cfg) -> CostTracker:
    config = AppConfig(data_dir=tmp_path, **cfg)
    return CostTracker(config)


def test_record_and_today_cost(tmp_path: Path) -> None:
    t = _tracker(tmp_path)
    t.record_cost(0.3)
    t.record_cost(0.2)
    assert t.today_cost() == pytest.approx(0.5)


def test_record_negative_rejected(tmp_path: Path) -> None:
    t = _tracker(tmp_path)
    with pytest.raises(ValueError):
        t.record_cost(-1)


def test_month_cost_aggregation(tmp_path: Path) -> None:
    t = _tracker(tmp_path)
    t.record_cost(1.0, when=date(2026, 6, 1))
    t.record_cost(2.0, when=date(2026, 6, 15))
    t.record_cost(5.0, when=date(2026, 5, 30))  # 上个月，不计入
    assert t.month_cost(when=date(2026, 6, 20)) == pytest.approx(3.0)


def test_remaining_budget(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=2.0, monthly_cost_limit=50.0)
    t.record_cost(0.5)
    assert t.remaining_daily_budget() == pytest.approx(1.5)
    assert t.remaining_monthly_budget() == pytest.approx(49.5)


def test_is_over_budget(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=1.0)
    assert t.is_over_budget() is False
    t.record_cost(1.5)
    assert t.is_over_budget() is True


def test_check_budget_daily_exceeded(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=1.0)
    t.record_cost(0.9)
    with pytest.raises(BudgetExceededError):
        t.check_budget(prospective_cost=0.2)


def test_check_budget_monthly_exceeded(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=100.0, monthly_cost_limit=5.0)
    t.record_cost(4.5)
    with pytest.raises(BudgetExceededError):
        t.check_budget(prospective_cost=1.0)


def test_check_budget_ok(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=2.0)
    t.record_cost(0.5)
    t.check_budget(prospective_cost=0.5)  # 不抛异常


def test_summary(tmp_path: Path) -> None:
    t = _tracker(tmp_path, daily_api_budget=2.0, monthly_cost_limit=50.0)
    t.record_cost(0.5)
    s = t.summary()
    assert s["today_cost"] == pytest.approx(0.5)
    assert s["remaining_today"] == pytest.approx(1.5)
    assert s["daily_budget"] == 2.0


def test_corrupt_ledger_treated_as_empty(tmp_path: Path) -> None:
    config = AppConfig(data_dir=tmp_path)
    usage = tmp_path / "api_usage.json"
    usage.parent.mkdir(parents=True, exist_ok=True)
    usage.write_text("garbage{", encoding="utf-8")
    t = CostTracker(config)
    assert t.today_cost() == 0.0
