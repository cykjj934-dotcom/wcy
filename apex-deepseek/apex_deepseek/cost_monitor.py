"""成本价值监测系统。

精准区分高/中/低价值调用，把 API 预算花在刀刃上：价值分级、用量监测、
B 级调用限流、动态预算分配建议、成本仪表盘。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .models import Usage, ValueTier

# 调用类型 -> 价值等级。
DEFAULT_CALL_TIERS: dict[str, ValueTier] = {
    # S 级（高价值）
    "variant_generate": ValueTier.S,
    "deep_summary": ValueTier.S,
    "feynman_review": ValueTier.S,
    "weekly_review": ValueTier.S,
    "monthly_review": ValueTier.S,
    # A 级（中价值）
    "socratic": ValueTier.A,
    "question_parse": ValueTier.A,
    "error_analysis": ValueTier.A,
    "proof_check": ValueTier.A,
    "solution_parse": ValueTier.A,
    # B 级（低价值）
    "simple_qa": ValueTier.B,
    "format_convert": ValueTier.B,
    "repeat_confirm": ValueTier.B,
}

# DeepSeek 计价（元 / 百万 token，近似值，可按实际调整）。
PRICE_INPUT_PER_M = 1.0
PRICE_OUTPUT_PER_M = 4.0

# 各价值等级的目标占比上限。
TIER_TARGETS: dict[ValueTier, float] = {
    ValueTier.S: 0.30, ValueTier.A: 0.50, ValueTier.B: 0.20
}

# B 级调用限流：滑动窗口内最大次数。
_B_TIER_LIMIT = 10
_B_TIER_WINDOW = 50  # 最近 N 次调用窗口


def estimate_cost(usage: Usage) -> float:
    """根据 token 用量估算费用（元）。

    Args:
        usage: token 用量（completion 与 reasoning 都按输出计价）。

    Returns:
        估算费用，保留 6 位小数。

    Examples:
        >>> from apex_deepseek import Usage
        >>> estimate_cost(Usage(prompt_tokens=1_000_000, completion_tokens=1_000_000))
        5.0
    """
    input_cost = usage.prompt_tokens / 1_000_000 * PRICE_INPUT_PER_M
    output_tokens = usage.completion_tokens + usage.reasoning_tokens
    output_cost = output_tokens / 1_000_000 * PRICE_OUTPUT_PER_M
    return round(input_cost + output_cost, 6)


def classify_call(call_type: str) -> ValueTier:
    """返回调用类型对应的价值等级（未知类型按 B 级处理）。"""
    return DEFAULT_CALL_TIERS.get(call_type, ValueTier.B)


@dataclass(slots=True)
class CallRecord:
    """一次调用的监测记录。"""

    call_type: str
    tier: ValueTier
    cost: float
    tokens: int
    xp_gained: int = 0


@dataclass(slots=True)
class CostMonitor:
    """成本价值监测器。"""

    records: list[CallRecord] = field(default_factory=list)
    _recent_tiers: deque = field(default_factory=lambda: deque(maxlen=_B_TIER_WINDOW))

    def record(
        self, call_type: str, cost: float, tokens: int = 0, *, xp_gained: int = 0
    ) -> CallRecord:
        """记录一次调用。"""
        tier = classify_call(call_type)
        rec = CallRecord(call_type, tier, round(cost, 6), tokens, xp_gained)
        self.records.append(rec)
        self._recent_tiers.append(tier)
        return rec

    def can_call(self, call_type: str) -> bool:
        """判断该调用是否被限流放行。

        B 级调用在最近窗口内超过上限时返回 False（建议改用本地或缓存）。
        S/A 级始终放行。
        """
        if classify_call(call_type) is not ValueTier.B:
            return True
        b_count = sum(1 for t in self._recent_tiers if t is ValueTier.B)
        return b_count < _B_TIER_LIMIT

    def total_cost(self) -> float:
        return round(sum(r.cost for r in self.records), 6)

    def tier_cost(self, tier: ValueTier) -> float:
        return round(sum(r.cost for r in self.records if r.tier is tier), 6)

    def tier_share(self) -> dict[str, float]:
        """各价值等级的费用占比。"""
        total = self.total_cost()
        if total == 0:
            return {t.value: 0.0 for t in ValueTier}
        return {t.value: round(self.tier_cost(t) / total, 4) for t in ValueTier}

    def cost_per_100_xp(self) -> float | None:
        """每 100 XP 的 API 成本（学习效率指标），无 XP 时返回 None。"""
        total_xp = sum(r.xp_gained for r in self.records)
        if total_xp == 0:
            return None
        return round(self.total_cost() / total_xp * 100, 4)

    def recommend_allocation(self, daily_budget: float) -> dict[str, float]:
        """按目标占比给出每日预算分配建议。"""
        return {t.value: round(daily_budget * share, 4) for t, share in TIER_TARGETS.items()}

    def over_target(self) -> list[str]:
        """返回超出目标占比的价值等级（用于提示优化）。"""
        share = self.tier_share()
        return [t.value for t, target in TIER_TARGETS.items() if share[t.value] > target]

    def dashboard(self, daily_budget: float | None = None) -> dict:
        """生成成本仪表盘数据。"""
        share = self.tier_share()
        data: dict = {
            "total_cost": self.total_cost(),
            "call_count": len(self.records),
            "tier_cost": {t.value: self.tier_cost(t) for t in ValueTier},
            "tier_share": share,
            "cost_per_100_xp": self.cost_per_100_xp(),
            "over_target_tiers": self.over_target(),
        }
        if daily_budget is not None:
            data["daily_budget"] = daily_budget
            data["budget_used_ratio"] = (
                round(self.total_cost() / daily_budget, 4) if daily_budget else 0.0
            )
            data["recommended_allocation"] = self.recommend_allocation(daily_budget)
        return data
