"""题型分类器测试。"""

from __future__ import annotations

import pytest

from apex_math import ProblemType, VerificationStrategy, classify
from apex_math.classifier import can_verify_locally, needs_ai, strategy_for


@pytest.mark.parametrize(
    "text,expected_type",
    [
        ("求函数 f(x)=x^3 的导数", ProblemType.CALCULUS),
        ("计算定积分 ∫x dx", ProblemType.CALCULUS),
        ("求极限 lim sin(x)/x", ProblemType.CALCULUS),
        ("化简 (x^2-1)/(x-1)", ProblemType.ALGEBRA_SIMPLIFY),
        ("解方程 x^2-5x+6=0", ProblemType.SOLVE_EQUATION),
        ("已知数列{a_n}的通项公式，求前n项和", ProblemType.SEQUENCE),
        ("证明 √2 是无理数", ProblemType.GEOMETRY_PROOF),
        ("用数学归纳法证明 1+2+...+n = n(n+1)/2", ProblemType.INDUCTION),
        ("构造辅助函数证明该不等式", ProblemType.CONSTRUCTION),
    ],
)
def test_classify_types(text: str, expected_type: ProblemType) -> None:
    result = classify(text)
    assert result.problem_type == expected_type


def test_strategy_mapping() -> None:
    assert strategy_for(ProblemType.CALCULUS) == VerificationStrategy.SYMPY_ONLY
    assert strategy_for(ProblemType.GEOMETRY_PROOF) == VerificationStrategy.AI_ONLY
    assert strategy_for(ProblemType.INEQUALITY_PROOF) == VerificationStrategy.SYMPY_AND_AI


def test_geometry_proof_needs_proof_keyword() -> None:
    # 仅有领域词但无"证明"不应判为几何证明
    r = classify("两条直线的位置关系")
    assert r.problem_type != ProblemType.GEOMETRY_PROOF


def test_inequality_proof() -> None:
    r = classify("证明不等式 x + 1/x ≥ 2 (x>0)")
    assert r.problem_type == ProblemType.INEQUALITY_PROOF
    assert r.strategy == VerificationStrategy.SYMPY_AND_AI


def test_needs_ai_helper() -> None:
    assert needs_ai(ProblemType.GEOMETRY_PROOF) is True
    assert needs_ai(ProblemType.CALCULUS) is False


def test_can_verify_locally_helper() -> None:
    assert can_verify_locally(ProblemType.CALCULUS) is True
    assert can_verify_locally(ProblemType.GEOMETRY_PROOF) is False


def test_unknown_classification() -> None:
    r = classify("今天天气不错")
    assert r.problem_type == ProblemType.UNKNOWN
    assert r.confidence < 0.5


def test_confidence_and_keywords() -> None:
    r = classify("求导数")
    assert r.confidence > 0.5
    assert r.matched_keywords
