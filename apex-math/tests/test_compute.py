"""代数/微积分/三角运算及错误路径补充测试。"""

from __future__ import annotations

import sympy as sp
import pytest

from apex_math import CalculationError, ErrorType, algebra, calculus, diagnose, trigonometry
from apex_math.error_diagnosis import _looks_like_domain_issue
from apex_math.parser import parse_expression


# ---- algebra ----


def test_solve_with_explicit_symbol() -> None:
    sols = algebra.solve("a*x + b = 0", symbol="x")
    assert sols == [sp.sympify("-b/a")]


def test_solve_multivar_without_symbol_raises() -> None:
    with pytest.raises(CalculationError):
        algebra.solve("a*y + b*z")  # 多变量且无 x，歧义


def test_solve_no_variable_raises() -> None:
    with pytest.raises(CalculationError):
        algebra.solve("2 + 3")


def test_solve_prefers_x() -> None:
    # 含 x 与其它变量时，默认对 x 求解
    sols = algebra.solve("x - k")
    assert sols == [sp.Symbol("k")]


def test_factor_or_roots() -> None:
    out = algebra.factor_or_roots("x**2 - 5*x + 6")
    assert set(out["roots"]) == {2, 3}
    assert out["factored"] == sp.sympify("(x - 2)*(x - 3)")


def test_algebra_errors() -> None:
    with pytest.raises(CalculationError):
        algebra.simplify(")(")
    with pytest.raises(CalculationError):
        algebra.expand(")(")
    with pytest.raises(CalculationError):
        algebra.factor(")(")


# ---- calculus ----


def test_differentiate_with_var() -> None:
    assert calculus.differentiate("x*y**2", var="y") == sp.sympify("2*x*y")


def test_indefinite_integral_with_var() -> None:
    assert calculus.integrate("y", var="y") == sp.sympify("y**2/2")


def test_limit_to_negative_infinity() -> None:
    assert calculus.limit("1/x", "x", "-oo") == 0


def test_taylor_around_point() -> None:
    s = calculus.taylor_series("1/(1-x)", around="0", order=3)
    assert s.subs(sp.Symbol("x"), 0) == 1


def test_calculus_errors() -> None:
    with pytest.raises(CalculationError):
        calculus.differentiate(")(")
    with pytest.raises(CalculationError):
        calculus.integrate(")(")
    with pytest.raises(CalculationError):
        calculus.limit(")(", "x", "0")


# ---- trigonometry ----


def test_trig_expand() -> None:
    assert trigonometry.trig_expand("sin(2*x)") == sp.sympify("2*sin(x)*cos(x)")


def test_to_sin_cos() -> None:
    expr = trigonometry.to_sin_cos("tan(x)")
    assert expr == sp.sympify("sin(x)/cos(x)")


def test_trig_errors() -> None:
    with pytest.raises(CalculationError):
        trigonometry.trig_simplify(")(")
    with pytest.raises(CalculationError):
        trigonometry.is_trig_identity(")(", "x")


# ---- error diagnosis: domain branch ----


def test_domain_error_diagnosis() -> None:
    d = diagnose("sqrt(x)", "x")
    assert d.has_error is True
    assert d.error_type == ErrorType.DOMAIN


def test_looks_like_domain_issue_unit() -> None:
    assert _looks_like_domain_issue(parse_expression("sqrt(x)"), parse_expression("x")) is True
    assert _looks_like_domain_issue(parse_expression("x"), parse_expression("x + 1")) is False
