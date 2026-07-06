"""成本价值监测测试。"""

from __future__ import annotations

import pytest

from apex_deepseek import CostMonitor, Usage, ValueTier, classify_call, estimate_cost


def test_estimate_cost() -> None:
    # 1M 输入 + 1M 输出 = 1 + 4 = 5 元
    cost = estimate_cost(Usage(prompt_tokens=1_000_000, completion_tokens=1_000_000))
    assert cost == pytest.approx(5.0)


def test_estimate_cost_includes_reasoning() -> None:
    cost = estimate_cost(Usage(prompt_tokens=0, completion_tokens=0, reasoning_tokens=1_000_000))
    assert cost == pytest.approx(4.0)


def test_classify_call() -> None:
    assert classify_call("variant_generate") is ValueTier.S
    assert classify_call("socratic") is ValueTier.A
    assert classify_call("simple_qa") is ValueTier.B
    assert classify_call("unknown_type") is ValueTier.B  # 未知按 B 级


def test_record_and_total() -> None:
    m = CostMonitor()
    m.record("variant_generate", 0.3, 1000)
    m.record("socratic", 0.2, 500)
    assert m.total_cost() == pytest.approx(0.5)
    assert m.tier_cost(ValueTier.S) == pytest.approx(0.3)


def test_tier_share() -> None:
    m = CostMonitor()
    m.record("variant_generate", 0.4)  # S
    m.record("socratic", 0.6)  # A
    share = m.tier_share()
    assert share["S"] == pytest.approx(0.4)
    assert share["A"] == pytest.approx(0.6)


def test_tier_share_empty() -> None:
    m = CostMonitor()
    assert m.tier_share()["S"] == 0.0


def test_b_tier_rate_limit() -> None:
    m = CostMonitor()
    # 前 10 次 B 级放行，第 11 次起限流
    for _ in range(10):
        assert m.can_call("simple_qa") is True
        m.record("simple_qa", 0.01)
    assert m.can_call("simple_qa") is False
    # S/A 级不受限
    assert m.can_call("variant_generate") is True


def test_cost_per_100_xp() -> None:
    m = CostMonitor()
    m.record("socratic", 0.82, xp_gained=100)
    assert m.cost_per_100_xp() == pytest.approx(0.82)


def test_cost_per_100_xp_no_xp() -> None:
    m = CostMonitor()
    m.record("socratic", 0.1)
    assert m.cost_per_100_xp() is None


def test_recommend_allocation() -> None:
    m = CostMonitor()
    alloc = m.recommend_allocation(2.0)
    assert alloc["S"] == pytest.approx(0.6)
    assert alloc["A"] == pytest.approx(1.0)
    assert alloc["B"] == pytest.approx(0.4)


def test_over_target() -> None:
    m = CostMonitor()
    m.record("simple_qa", 1.0)  # B 级 100% > 目标 20%
    assert "B" in m.over_target()


def test_dashboard() -> None:
    m = CostMonitor()
    m.record("variant_generate", 0.45, 1000, xp_gained=50)
    m.record("socratic", 0.50, 800, xp_gained=50)
    m.record("simple_qa", 0.16, 200, xp_gained=10)
    dash = m.dashboard(daily_budget=2.0)
    assert dash["total_cost"] == pytest.approx(1.11)
    assert dash["call_count"] == 3
    assert "tier_share" in dash
    assert dash["daily_budget"] == 2.0
    assert "recommended_allocation" in dash
    assert dash["cost_per_100_xp"] is not None
