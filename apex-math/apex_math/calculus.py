"""微积分运算：求导、积分、极限、级数。"""

from __future__ import annotations

import sympy as sp

from .exceptions import CalculationError
from .parser import parse_expression

_OO = sp.oo


def _symbol(expr: sp.Expr, var: str | None) -> sp.Symbol:
    if var is not None:
        return sp.Symbol(var)
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    if not syms:
        return sp.Symbol("x")
    for s in syms:
        if s.name == "x":
            return s
    return syms[0]


def differentiate(text: str, var: str | None = None, order: int = 1) -> sp.Expr:
    """求导。

    Args:
        text: 表达式。
        var: 自变量，缺省自动选取（优先 x）。
        order: 求导阶数。

    Returns:
        导数表达式。

    Examples:
        >>> differentiate("x**3")
        3*x**2
        >>> differentiate("sin(x)", order=2)
        -sin(x)
    """
    try:
        expr = parse_expression(text)
        return sp.diff(expr, _symbol(expr, var), order)
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"求导失败：{exc}") from exc


def integrate(text: str, var: str | None = None,
              lower: str | None = None, upper: str | None = None) -> sp.Expr:
    """不定积分或定积分。

    Args:
        text: 被积表达式。
        var: 积分变量。
        lower, upper: 定积分上下限（同时提供则求定积分）。

    Returns:
        积分结果（不定积分不含常数 C，调用方按需补充）。

    Examples:
        >>> integrate("2*x")
        x**2
        >>> integrate("x", lower="0", upper="1")
        1/2
    """
    try:
        expr = parse_expression(text)
        sym = _symbol(expr, var)
        if lower is not None and upper is not None:
            lo = parse_expression(lower)
            hi = parse_expression(upper)
            return sp.integrate(expr, (sym, lo, hi))
        return sp.integrate(expr, sym)
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"积分失败：{exc}") from exc


def limit(text: str, var: str, to: str, direction: str = "+") -> sp.Expr:
    """求极限。

    Args:
        text: 表达式。
        var: 趋近变量。
        to: 趋近目标（可为 ``oo`` / ``-oo`` / 数值）。
        direction: 单侧方向 ``"+"`` / ``"-"``，或 ``"+-"`` 双侧。

    Returns:
        极限值。

    Examples:
        >>> limit("sin(x)/x", "x", "0")
        1
    """
    try:
        expr = parse_expression(text)
        sym = sp.Symbol(var)
        target = _parse_point(to)
        return sp.limit(expr, sym, target, dir=direction)
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"求极限失败：{exc}") from exc


def taylor_series(text: str, var: str = "x", around: str = "0", order: int = 6) -> sp.Expr:
    """泰勒级数展开（保留到 order 阶）。"""
    try:
        expr = parse_expression(text)
        sym = sp.Symbol(var)
        return sp.series(expr, sym, _parse_point(around), order).removeO()
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"级数展开失败：{exc}") from exc


def _parse_point(value: str) -> sp.Expr:
    text = str(value).strip().lower()
    if text in ("oo", "+oo", "inf", "infinity", "∞", "+∞"):
        return _OO
    if text in ("-oo", "-inf", "-infinity", "-∞"):
        return -_OO
    return parse_expression(value)
