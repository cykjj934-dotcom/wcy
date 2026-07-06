"""多维同构校验测试 —— 含等价性准确率验证。"""

from __future__ import annotations

import pytest

from apex_math import EquivalenceError, are_equivalent, check_equivalence
from apex_math.parser import parse_expression

# (expr1, expr2, 期望等价)
EQUIVALENT_PAIRS = [
    ("sin(x)**2 + cos(x)**2", "1"),
    (r"\frac{x^2-1}{x-1}", "x + 1"),
    ("(x+1)**2", "x**2 + 2*x + 1"),
    ("sin(2*x)", "2*sin(x)*cos(x)"),
    ("(a+b)**3", "a**3 + 3*a**2*b + 3*a*b**2 + b**3"),
    ("log(x*y)", "log(x) + log(y)"),
    ("x**2 - y**2", "(x-y)*(x+y)"),
    ("tan(x)", "sin(x)/cos(x)"),
    ("exp(log(x))", "x"),
    ("1/(1/x)", "x"),
    (r"\sqrt{x^2}", "Abs(x)"),
    ("cos(2*x)", "1 - 2*sin(x)**2"),
]

NON_EQUIVALENT_PAIRS = [
    ("x + 1", "x + 2"),
    ("sin(x)", "cos(x)"),
    ("x**2", "x**3"),
    ("2*x", "x"),
    ("x**2 + 1", "(x+1)**2"),
    ("log(x+y)", "log(x) + log(y)"),
    ("x - 1", "1 - x"),
    ("sqrt(x)", "x"),
]


@pytest.mark.parametrize("a,b", EQUIVALENT_PAIRS)
def test_equivalent_pairs(a: str, b: str) -> None:
    result = check_equivalence(a, b)
    assert result.is_equivalent is True, f"{a} 应等价于 {b}"
    assert result.confidence >= 0.9


@pytest.mark.parametrize("a,b", NON_EQUIVALENT_PAIRS)
def test_non_equivalent_pairs(a: str, b: str) -> None:
    result = check_equivalence(a, b)
    assert result.is_equivalent is False, f"{a} 不应等价于 {b}"


def test_accuracy_above_99_percent() -> None:
    """等价性判断准确率 ≥ 99%（验收标准）。"""
    cases = [(a, b, True) for a, b in EQUIVALENT_PAIRS]
    cases += [(a, b, False) for a, b in NON_EQUIVALENT_PAIRS]
    correct = sum(
        1 for a, b, expected in cases if check_equivalence(a, b).is_equivalent == expected
    )
    accuracy = correct / len(cases)
    assert accuracy >= 0.99, f"准确率 {accuracy:.2%} 低于 99%"


def test_confidence_for_algebraic_proof() -> None:
    r = check_equivalence("sin(x)**2 + cos(x)**2", "1")
    assert r.confidence == 1.0
    assert "algebraic" in r.method or "numeric" in r.method


def test_counter_example_provided() -> None:
    r = check_equivalence("x + 1", "x + 2")
    assert r.is_equivalent is False
    assert r.counter_example is not None


def test_details_populated() -> None:
    r = check_equivalence("x**2", "x*x")
    assert "algebraic" in r.details or "numeric" in r.details


def test_numeric_only_method() -> None:
    r = check_equivalence("sin(x)**2 + cos(x)**2", "1", method="numeric")
    assert r.is_equivalent is True


def test_algebraic_only_method() -> None:
    r = check_equivalence("(x+1)**2", "x**2 + 2*x + 1", method="algebraic")
    assert r.is_equivalent is True


def test_both_method() -> None:
    r = check_equivalence("x**2 - 1", "(x-1)*(x+1)", method="both")
    assert r.is_equivalent is True


def test_constants_equivalence() -> None:
    assert are_equivalent("2 + 2", "4") is True
    assert are_equivalent("1/2", "0.5") is True


def test_expr_objects_accepted() -> None:
    e1 = parse_expression("x**2 - 1")
    e2 = parse_expression("(x-1)*(x+1)")
    assert check_equivalence(e1, e2).is_equivalent is True


def test_invalid_expression_raises() -> None:
    with pytest.raises(EquivalenceError):
        check_equivalence("@@@", "x")


def test_bool_protocol() -> None:
    assert bool(check_equivalence("x", "x")) is True
