"""apex-review-engine 本期方法论提炼测试。"""

from __future__ import annotations

from apex_db import Database

from apex_review_engine import Period, extract_period_methodology

from .conftest import REF_DATE


class TestPeriodMethodology:
    def test_includes_generic_principles(self, review_db: Database) -> None:
        principles = extract_period_methodology(review_db, Period.for_week(REF_DATE))
        assert any("定义域优先" in p for p in principles)
        assert any("结果检验三步法" in p for p in principles)

    def test_includes_method_principle(self, review_db: Database) -> None:
        # q3 含「分类讨论」→ 应提炼出含参分类法原则。
        principles = extract_period_methodology(review_db, Period.for_week(REF_DATE))
        assert any("分类" in p for p in principles)

    def test_empty_period_still_has_generic(self, review_db: Database) -> None:
        principles = extract_period_methodology(review_db, Period.for_month(2026, 1))
        assert len(principles) >= 2  # 通用原则兜底


