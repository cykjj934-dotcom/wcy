"""错误诊断与运算测试。"""

from __future__ import annotations

import pytest
import sympy as sp

from apex_math import ErrorType, calculus, diagnose
from apex_math import algebra, trigonometry
from apex_math.calculus import differentiate, integrate, limit
from apex_math.proof_checker import check_proof_logic


def test_missing_integration_constant() -> None:
    d = diagnose("x**2", "x**2 + C")
    assert d.has_error is True
    assert d.error_type == ErrorType.FORMULA
    assert "C" in d.detail or "常数" in d.detail


def test_correct_answer_no_error() -> None:
    d = diagnose("x + 1", "1 + x")
    assert d.has_error is False
    assert d.error_type == ErrorType.NONE


def test_sign_error() -> None:
    d = diagnose("-x + 1", "x - 1")
    assert d.has_error is True
    assert d.error_type == ErrorType.CALCULATION


def test_coefficient_error() -> None:
    d = diagnose("4*x", "2*x")
    assert d.has_error is True
    assert d.error_type == ErrorType.CALCULATION


def test_unparseable_answer_flags_ai() -> None:
    d = diagnose("由三角形全等可知", "AB = CD")
    assert d.error_type in (ErrorType.UNKNOWN, ErrorType.CALCULATION)


def test_suggestions_present() -> None:
    d = diagnose("x**2", "x**2 + C")
    assert d.suggestions


# ---- 运算正确性（验收：代数/微积分/三角）----


def test_algebra_ops() -> None:
    assert algebra.simplify("(x**2 - 1)/(x - 1)") == sp.Symbol("x") + 1
    assert algebra.expand("(x + 1)**2") == sp.sympify("x**2 + 2*x + 1")
    assert algebra.factor("x**2 - 1") == sp.sympify("(x - 1)*(x + 1)")
    assert algebra.solve("x**2 - 5*x + 6 = 0") == [2, 3]


def test_calculus_ops() -> None:
    assert differentiate("x**3") == sp.sympify("3*x**2")
    assert differentiate("sin(x)", order=2) == sp.sympify("-sin(x)")
    assert integrate("2*x") == sp.Symbol("x") ** 2
    assert integrate("x", lower="0", upper="1") == sp.Rational(1, 2)
    assert limit("sin(x)/x", "x", "0") == 1
    assert limit("(1 + 1/x)**x", "x", "oo") == sp.E


def test_trig_ops() -> None:
    assert trigonometry.trig_simplify("sin(x)**2 + cos(x)**2") == 1
    assert trigonometry.is_trig_identity("sin(2*x)", "2*sin(x)*cos(x)") is True
    assert trigonometry.is_trig_identity("sin(x)", "cos(x)") is False


def test_taylor_series() -> None:
    s = calculus.taylor_series("exp(x)", order=4)
    # e^x ≈ 1 + x + x²/2 + x³/6
    assert s.subs(sp.Symbol("x"), 0) == 1


def test_local_proof_check() -> None:
    r = check_proof_logic("证明等式", ["x^2 - 1 = (x-1)(x+1)"])
    assert r.is_correct is True
    assert r.source == "local"


def test_proof_check_with_injected_ai() -> None:
    class FakeAI:
        def check_proof(self, ctx, steps, standard, depth) -> dict:
            return {
                "is_correct": True,
                "step_results": [{"index": 0, "description": s, "ok": True} for s in steps],
                "logic_gaps": [],
                "suggestions": ["写得不错"],
                "confidence": 0.95,
                "summary": "逻辑完整",
            }

    r = check_proof_logic("证明 √2 无理数", ["假设 √2=p/q"], ai_client=FakeAI())
    assert r.source == "ai"
    assert r.is_correct is True
    assert r.confidence == 0.95


def test_proof_check_bad_ai_response() -> None:
    from apex_math.exceptions import ProofCheckError

    class BadAI:
        def check_proof(self, ctx, steps, standard, depth) -> dict:
            return {"oops": True}

    try:
        check_proof_logic("x", ["y"], ai_client=BadAI())
        assert False, "应抛出 ProofCheckError"
    except ProofCheckError:
        pass


def test_local_proof_induction_missing_base_case() -> None:
    r = check_proof_logic("用数学归纳法证明", ["归纳假设 n=k 时成立", "推出 n=k+1 时成立"])
    assert any("基例" in s for s in r.suggestions)


def test_local_proof_contradiction_suggestion() -> None:
    r = check_proof_logic("用反证法证明命题", ["假设结论不成立", "推导一通"])
    assert any("矛盾" in s for s in r.suggestions)


def test_proof_check_ai_raises_wrapped() -> None:
    from apex_math.exceptions import ProofCheckError

    class RaisingAI:
        def check_proof(self, ctx, steps, standard, depth) -> dict:
            raise RuntimeError("网络不可用")

    with pytest.raises(ProofCheckError):
        check_proof_logic("x", ["y"], ai_client=RaisingAI())


def test_proof_check_with_step_objects() -> None:
    from apex_math.models import Step

    steps = [Step(index=0, raw="x^2 - 1 = (x-1)(x+1)")]
    r = check_proof_logic("证明等式", steps)
    assert r.is_correct is True
