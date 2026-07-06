"""apex-socrates 错误类型识别测试。"""

from __future__ import annotations

from apex_deepseek import Problem
from apex_math import ErrorType

from apex_socrates import (
    SocraticErrorType,
    analyze_error_type,
    looks_algebraic,
    map_math_error,
)


class TestLooksAlgebraic:
    def test_algebraic(self) -> None:
        assert looks_algebraic("2*x + 1")
        assert looks_algebraic("x^2-2x-3>=0")

    def test_prose(self) -> None:
        assert not looks_algebraic("奇函数，单调递增")
        assert not looks_algebraic("因为对顶角相等")

    def test_empty(self) -> None:
        assert not looks_algebraic("")
        assert not looks_algebraic("   ")

    def test_bare_letters(self) -> None:
        # 纯字母（如答案 "x"）按代数处理。
        assert looks_algebraic("x")


class TestMapMathError:
    def test_calculation(self) -> None:
        assert map_math_error(ErrorType.CALCULATION) is SocraticErrorType.CALCULATION_SLIP

    def test_formula(self) -> None:
        assert map_math_error(ErrorType.FORMULA) is SocraticErrorType.FORMULA_ERROR

    def test_domain_to_concept(self) -> None:
        assert map_math_error(ErrorType.DOMAIN) is SocraticErrorType.CONCEPT_CONFUSION

    def test_method(self) -> None:
        assert map_math_error(ErrorType.METHOD_CHOICE) is SocraticErrorType.METHOD_IMPROPER

    def test_none_is_correct(self) -> None:
        assert map_math_error(ErrorType.NONE) is SocraticErrorType.CORRECT

    def test_unknown(self) -> None:
        assert map_math_error(ErrorType.UNKNOWN) is SocraticErrorType.UNKNOWN


class TestAnalyzeErrorType:
    def setup_method(self) -> None:
        self.problem = Problem(content="求 f(x)=x^2 的导数", answer="2*x", knowledge_points=["导数"])

    def test_correct_answer(self) -> None:
        a = analyze_error_type(self.problem, "2x")
        assert a.is_correct
        assert a.error_type is SocraticErrorType.CORRECT
        assert a.confidence >= 0.9

    def test_correct_equivalent_form(self) -> None:
        a = analyze_error_type(self.problem, "x + x")
        assert a.is_correct

    def test_blank_is_no_idea(self) -> None:
        a = analyze_error_type(self.problem, "")
        assert a.error_type is SocraticErrorType.NO_IDEA
        assert a.suggested_hint_level == 1

    def test_blank_with_empty_steps(self) -> None:
        a = analyze_error_type(self.problem, "   ", ["", "  "])
        assert a.error_type is SocraticErrorType.NO_IDEA

    def test_wrong_answer_classified(self) -> None:
        a = analyze_error_type(self.problem, "x")
        assert not a.is_correct
        assert a.error_type is not SocraticErrorType.CORRECT
        assert a.error_detail

    def test_step_error_location(self) -> None:
        # 含一处明显错误步骤的推导。
        steps = ["f(x) = x^2", "f'(x) = 2x", "f'(1) = 3"]  # 2*1=2，非 3
        a = analyze_error_type(self.problem, "3", steps, standard_solution="2")
        assert not a.is_correct
        # 定位到出错步骤（或至少识别为错误）。
        assert a.error_location >= 1 or a.error_type.is_error

    def test_suggested_strategy_present(self) -> None:
        a = analyze_error_type(self.problem, "x")
        assert a.suggested_strategy

    def test_standard_solution_fallback_to_answer(self) -> None:
        # 不传 standard_solution 时用 problem.answer 判定正确性。
        a = analyze_error_type(Problem(content="q", answer="5"), "5")
        assert a.is_correct


class TestAnalyzeWithAI:
    def test_ai_classifies_when_local_unknown(self, make_client) -> None:
        # 非代数题（无法本地解析）→ 本地 UNKNOWN → AI 分类。
        problem = Problem(content="证明：三角形内角和为180度", answer="几何证明")
        client = make_client(
            [{"error_type": "核心概念混淆", "error_location": 2, "error_detail": "混淆了平行线性质"}]
        )
        a = analyze_error_type(problem, "因为对顶角相等所以...", ["步骤一", "步骤二"],
                               standard_solution="利用平行线同位角", client=client)
        assert a.error_type is SocraticErrorType.CONCEPT_CONFUSION
        assert a.error_location == 2
        assert "平行线" in a.error_detail

    def test_ai_failure_keeps_unknown(self, make_client) -> None:
        problem = Problem(content="证明题", answer="几何证明")
        client = make_client([])  # 无响应 → AI 失败
        a = analyze_error_type(problem, "乱写一通的非代数内容", standard_solution="标准证明",
                               client=client)
        assert a.error_type is SocraticErrorType.UNKNOWN

    def test_ai_bad_location_defaults(self, make_client) -> None:
        # AI 返回非法 error_location → 容错为 -1。
        problem = Problem(content="证明题", answer="几何证明")
        client = make_client(
            [{"error_type": "方法选择不当", "error_location": "第二步", "error_detail": "绕远了"}]
        )
        a = analyze_error_type(problem, "一堆中文论述内容", standard_solution="标准方法",
                               client=client)
        assert a.error_type is SocraticErrorType.METHOD_IMPROPER
        assert a.error_location == -1

    def test_prose_exact_match_is_correct(self) -> None:
        # 自然语言答案与标准答案完全一致 → 判正确（不走 SymPy 误判）。
        a = analyze_error_type(Problem(content="判断奇偶性", answer="奇函数"), "奇函数")
        assert a.is_correct
