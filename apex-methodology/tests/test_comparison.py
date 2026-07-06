"""apex-methodology 方法对比测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.models import Solution

from apex_methodology import NoSolutionsError, compare_methods
from apex_methodology.comparison import _grade_solution


class TestGradeSolution:
    def test_optimal_clever_fast(self) -> None:
        sol = Solution(question_id=1, method_name="数形结合", content="", method_type="巧解",
                       computation_load=0.2, difficulty=0.5, is_optimal=True)
        graded = _grade_solution(sol)
        assert graded.is_optimal
        assert graded.computation <= 2  # 计算量小
        assert graded.speed >= 4  # 巧解快

    def test_brute_force_slow_general(self) -> None:
        sol = Solution(question_id=1, method_name="暴力计算", content="", method_type="暴力解",
                       computation_load=0.9, difficulty=0.4)
        graded = _grade_solution(sol)
        assert graded.computation >= 4
        assert graded.generality >= 4
        assert graded.speed <= 2

    def test_overall_score(self) -> None:
        sol = Solution(question_id=1, method_name="m", content="", method_type="最优解",
                       computation_load=0.2, difficulty=0.2)
        graded = _grade_solution(sol)
        assert graded.overall > 12  # 速度高+计算少+稳


class TestCompareMethods:
    def test_compare(self, seeded_db: Database) -> None:
        cmp = compare_methods(seeded_db, seeded_db._ids["q1"])
        assert len(cmp.comparisons) == 2
        assert cmp.fastest in ("换元法", "数形结合")
        assert cmp.most_general
        assert cmp.least_computation
        assert "推荐" in cmp.recommendation

    def test_optimal_recommended(self, seeded_db: Database) -> None:
        # 数形结合是 is_optimal=True，应被推荐。
        cmp = compare_methods(seeded_db, seeded_db._ids["q1"])
        assert "数形结合" in cmp.recommendation

    def test_single_solution_raises(self, seeded_db: Database) -> None:
        with pytest.raises(NoSolutionsError):
            compare_methods(seeded_db, seeded_db._ids["q2"])  # 无解法

    def test_ai_recommendation(self, seeded_db: Database, make_client) -> None:
        client = make_client(["换元法适合代数化简，数形结合适合直观判断最值。"])
        cmp = compare_methods(seeded_db, seeded_db._ids["q1"], client=client)
        assert cmp.source == "ai"
        assert "数形结合" in cmp.recommendation

    def test_ai_failure_falls_back(self, seeded_db: Database, make_client) -> None:
        client = make_client([])  # 无响应 → 回退本地
        cmp = compare_methods(seeded_db, seeded_db._ids["q1"], client=client)
        assert cmp.source == "local"
        assert cmp.recommendation

    def test_to_dict(self, seeded_db: Database) -> None:
        cmp = compare_methods(seeded_db, seeded_db._ids["q1"])
        d = cmp.to_dict()
        assert d["question_id"] == seeded_db._ids["q1"]
        assert len(d["comparisons"]) == 2
