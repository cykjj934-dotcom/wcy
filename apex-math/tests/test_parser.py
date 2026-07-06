"""解析器测试。"""

from __future__ import annotations

import sympy as sp
import pytest

from apex_math import ParseError, parse_equation, parse_expression, split_relation
from apex_math.parser import free_symbols, latex_to_sympy_str


@pytest.mark.parametrize(
    "latex,expected",
    [
        (r"\sin^2 x + \cos^2 x", "sin(x)**2 + cos(x)**2"),
        (r"\frac{1}{2}", "1/2"),
        (r"\sqrt{4}", "2"),
        (r"\sqrt[3]{27}", "3"),
        (r"\pi", "pi"),
        (r"\lg 1000", "3"),
        (r"2 \cdot 3", "6"),
        (r"|{-5}|", "5"),
    ],
)
def test_latex_parsing(latex: str, expected: str) -> None:
    assert parse_expression(latex) == sp.sympify(expected)


def test_nested_frac() -> None:
    expr = parse_expression(r"\frac{\frac{1}{2}}{3}")
    assert expr == sp.Rational(1, 6)


def test_empty_expression_raises() -> None:
    with pytest.raises(ParseError):
        parse_expression("")
    with pytest.raises(ParseError):
        parse_expression("   ")


def test_invalid_expression_raises() -> None:
    with pytest.raises(ParseError):
        parse_expression(")(+*")


def test_brace_mismatch_raises() -> None:
    with pytest.raises(ParseError):
        parse_expression(r"\frac{1}{2")


def test_parse_equation() -> None:
    eq = parse_equation("x^2 - 1 = 0")
    assert eq == sp.Eq(sp.Symbol("x") ** 2 - 1, 0)


def test_parse_equation_without_equals_raises() -> None:
    with pytest.raises(ParseError):
        parse_equation("x^2 - 1")


def test_split_relation_inequality() -> None:
    left, op, right = split_relation("x + 1 >= 2")
    assert op == ">="
    assert "x" in left


def test_split_relation_no_operator() -> None:
    left, op, right = split_relation("x + 1")
    assert op == ""
    assert right == ""


def test_free_symbols() -> None:
    syms = free_symbols("x*y + z")
    assert {s.name for s in syms} == {"x", "y", "z"}


def test_latex_to_sympy_str_passthrough() -> None:
    # 普通表达式不应被破坏
    assert "x" in latex_to_sympy_str("x + 1")


# ---- 回归：SymPy 内置名劫持高中常用符号 ----
@pytest.mark.parametrize("name", ["S", "O", "N", "Q"])
def test_builtin_names_parse_as_plain_symbols(name: str) -> None:
    """S(面积/前n项和)、O(原点)、N/Q(几何点) 不应被 SymPy 内置对象劫持。"""
    expr = parse_expression(name)
    assert isinstance(expr, sp.Symbol) and expr.name == name


def test_area_symbol_arithmetic_does_not_crash() -> None:
    # 旧实现 parse_expression("S") 会抛 AttributeError 崩溃
    assert parse_expression("2*S") == 2 * sp.Symbol("S")


def test_greek_function_names_are_symbols() -> None:
    # beta/gamma 旧实现是特殊函数类，alpha+beta 直接 TypeError 崩溃
    a, b, g = sp.symbols("alpha beta gamma")
    assert parse_expression(r"\alpha + \beta + \gamma") == a + b + g


def test_lambda_keyword_parses() -> None:
    # lambda 是 Python 保留字，须改写为 lamda
    expr = parse_expression(r"\lambda^2 - 3\lambda + 2")
    assert expr == sp.Symbol("lamda") ** 2 - 3 * sp.Symbol("lamda") + 2


# ---- 回归：带底数的对数 ----
@pytest.mark.parametrize(
    "latex,expected",
    [
        (r"\log_2 8", "3"),
        (r"\log_{2} 8", "3"),
        (r"\log_{10} 1000", "3"),
        (r"\log_4 2", "1/2"),  # SymPy 不自动约简 log(2)/log(4)，故用 simplify 比较
    ],
)
def test_log_with_base(latex: str, expected: str) -> None:
    assert sp.simplify(parse_expression(latex) - sp.sympify(expected)) == 0


def test_log_base_with_paren_argument() -> None:
    x = sp.Symbol("x")
    assert parse_expression(r"\log_3 (x+1)") == sp.log(x + 1) / sp.log(3)


# ---- 回归：奇次根号下负数取实根 ----
@pytest.mark.parametrize(
    "latex,expected",
    [
        (r"\sqrt[3]{-8}", -2),
        (r"\sqrt[5]{-32}", -2),
        (r"\sqrt[3]{27}", 3),
    ],
)
def test_odd_real_root_of_negative(latex: str, expected: int) -> None:
    assert parse_expression(latex) == expected


def test_symbolic_root_keeps_principal_form() -> None:
    # 含变量时保持主根写法，避免引入 Piecewise
    assert parse_expression(r"\sqrt[3]{x}") == sp.Symbol("x") ** sp.Rational(1, 3)


# ---- 回归：非表达式结果（坐标点）应抛干净 ParseError 而非崩溃 ----
def test_tuple_input_raises_parse_error() -> None:
    with pytest.raises(ParseError):
        parse_expression("(1,2)")


# ---- 回归：e 是普通符号（离心率），不转欧拉数 ----
def test_e_is_plain_symbol_not_euler() -> None:
    assert parse_expression("e") == sp.Symbol("e")
    # 离心率平方应为符号平方，而非 exp(2)=e²≈7.389
    assert parse_expression("e^2") == sp.Symbol("e") ** 2
    assert parse_expression("e^2") != sp.exp(2)


def test_natural_exponential_via_exp_still_works() -> None:
    x = sp.Symbol("x")
    assert parse_expression(r"\exp(x)") == sp.exp(x)
    assert sp.diff(parse_expression(r"\exp(x)"), x) == sp.exp(x)
