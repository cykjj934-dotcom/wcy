"""三角运算：三角化简、展开、恒等变换。"""

from __future__ import annotations

import sympy as sp

from .exceptions import CalculationError
from .parser import parse_expression


def trig_simplify(text: str) -> sp.Expr:
    """三角化简（优先使用 ``trigsimp``）。

    Examples:
        >>> trig_simplify("sin(x)**2 + cos(x)**2")
        1
    """
    try:
        return sp.trigsimp(parse_expression(text))
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"三角化简失败：{exc}") from exc


def trig_expand(text: str) -> sp.Expr:
    """三角展开（和差角、倍角展开）。

    Examples:
        >>> trig_expand("sin(2*x)")
        2*sin(x)*cos(x)
    """
    try:
        return sp.expand_trig(parse_expression(text))
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"三角展开失败：{exc}") from exc


def to_sin_cos(text: str) -> sp.Expr:
    """把表达式中的 tan/cot/sec/csc 改写为干净的 sin/cos 形式。

    Examples:
        >>> to_sin_cos("tan(x)")
        sin(x)/cos(x)
    """
    try:
        expr = parse_expression(text)
        a = sp.Wild("a")
        expr = expr.replace(sp.tan(a), sp.sin(a) / sp.cos(a))
        expr = expr.replace(sp.cot(a), sp.cos(a) / sp.sin(a))
        expr = expr.replace(sp.sec(a), 1 / sp.cos(a))
        expr = expr.replace(sp.csc(a), 1 / sp.sin(a))
        return expr
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"改写失败：{exc}") from exc


def is_trig_identity(left: str, right: str) -> bool:
    """判断两个三角表达式是否恒等。

    Examples:
        >>> is_trig_identity("sin(2*x)", "2*sin(x)*cos(x)")
        True
    """
    try:
        diff = parse_expression(left) - parse_expression(right)
        return sp.simplify(sp.trigsimp(diff)) == 0
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"三角恒等判断失败：{exc}") from exc
