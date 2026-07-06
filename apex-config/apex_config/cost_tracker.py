"""API 成本追踪器。

记录每日 API 花费，提供今日/本月花费、剩余预算查询与超支判断。
为了保持 apex-config 的独立性（不依赖数据库），用量数据以 JSON 文件
形式存储在 ``<data_dir>/api_usage.json``。线程/进程安全通过原子写实现。
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

from .exceptions import BudgetExceededError
from .models import AppConfig


class CostTracker:
    """按天累计 API 花费，并对预算进行判断。

    Examples:
        >>> from apex_config import AppConfig
        >>> import tempfile, pathlib
        >>> cfg = AppConfig(data_dir=pathlib.Path(tempfile.mkdtemp()))
        >>> tracker = CostTracker(cfg)
        >>> tracker.record_cost(0.5)
        0.5
        >>> tracker.today_cost()
        0.5
    """

    def __init__(self, config: AppConfig, *, usage_path: Path | None = None) -> None:
        """初始化追踪器。

        Args:
            config: 应用配置，用于读取预算与 data_dir。
            usage_path: 可选，覆盖用量文件路径（主要用于测试）。
        """
        self._config = config
        self._path = usage_path or (config.data_dir / "api_usage.json")

    # ---- 读写底层 ----

    def _load(self) -> dict[str, float]:
        if not self._path.exists():
            return {}
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # 损坏的用量文件不应阻塞业务，按空账本处理。
            return {}
        if not isinstance(raw, dict):
            return {}
        return {str(k): float(v) for k, v in raw.items()}

    def _save(self, ledger: dict[str, float]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # 原子写：先写临时文件再 rename，避免并发/崩溃产生半截文件。
        fd, tmp_name = tempfile.mkstemp(dir=str(self._path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(ledger, handle, ensure_ascii=False, indent=2)
            os.replace(tmp_name, self._path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    # ---- 对外 API ----

    def record_cost(self, amount: float, *, when: date | None = None) -> float:
        """累加一笔 API 花费。

        Args:
            amount: 本次花费（元），必须 >= 0。
            when: 记账日期，默认今天。

        Returns:
            记账后该日的累计花费。

        Raises:
            ValueError: amount 为负数。
        """
        if amount < 0:
            raise ValueError("花费金额不能为负数。修复建议：传入 >= 0 的数值。")
        day = (when or _today()).isoformat()
        ledger = self._load()
        ledger[day] = round(ledger.get(day, 0.0) + amount, 6)
        self._save(ledger)
        return ledger[day]

    def today_cost(self, *, when: date | None = None) -> float:
        """返回指定日（默认今天）的累计花费。"""
        day = (when or _today()).isoformat()
        return self._load().get(day, 0.0)

    def month_cost(self, *, when: date | None = None) -> float:
        """返回指定月份（默认本月）的累计花费。"""
        ref = when or _today()
        prefix = f"{ref.year:04d}-{ref.month:02d}-"
        ledger = self._load()
        return round(sum(v for k, v in ledger.items() if k.startswith(prefix)), 6)

    def remaining_daily_budget(self, *, when: date | None = None) -> float:
        """返回今日剩余预算（可能为负，表示已超支）。"""
        return round(self._config.daily_api_budget - self.today_cost(when=when), 6)

    def remaining_monthly_budget(self, *, when: date | None = None) -> float:
        """返回本月剩余预算（可能为负，表示已超支）。"""
        return round(self._config.monthly_cost_limit - self.month_cost(when=when), 6)

    def is_over_budget(self, *, when: date | None = None) -> bool:
        """今日或本月任一超支即返回 True。"""
        return (
            self.remaining_daily_budget(when=when) < 0
            or self.remaining_monthly_budget(when=when) < 0
        )

    def check_budget(self, *, prospective_cost: float = 0.0, when: date | None = None) -> None:
        """在发起一次 API 调用前检查预算是否够用。

        Args:
            prospective_cost: 本次调用预计花费，用于「事前」判断。
            when: 参考日期，默认今天。

        Raises:
            BudgetExceededError: 加上本次花费后将超出今日或本月预算。
        """
        day_after = self.today_cost(when=when) + prospective_cost
        if day_after > self._config.daily_api_budget:
            raise BudgetExceededError(
                f"今日 API 预算不足：已用 {self.today_cost(when=when):.4f} 元，"
                f"预算 {self._config.daily_api_budget:.2f} 元。\n"
                f"修复建议：开启 analysis_local_first 优先本地分析，或调高 daily_api_budget。"
            )
        month_after = self.month_cost(when=when) + prospective_cost
        if month_after > self._config.monthly_cost_limit:
            raise BudgetExceededError(
                f"本月 API 预算不足：已用 {self.month_cost(when=when):.4f} 元，"
                f"上限 {self._config.monthly_cost_limit:.2f} 元。\n"
                f"修复建议：等待下月重置，或调高 monthly_cost_limit。"
            )

    def summary(self, *, when: date | None = None) -> dict[str, float]:
        """返回用量概要，便于 UI 一次性展示。"""
        return {
            "today_cost": self.today_cost(when=when),
            "month_cost": self.month_cost(when=when),
            "daily_budget": self._config.daily_api_budget,
            "monthly_limit": self._config.monthly_cost_limit,
            "remaining_today": self.remaining_daily_budget(when=when),
            "remaining_month": self.remaining_monthly_budget(when=when),
        }


def _today() -> date:
    return datetime.now().date()
