"""代数运算：化简、展开、因式分解、解方程。"""

from __future__ import annotations

import sympy as sp

from .exceptions import CalculationError
from .parser import parse_equation, parse_expression


def simplify(text: str) -> sp.Expr:
    """化简表达式。

    Args:
        text: LaTeX/文本表达式。

    Returns:
        化简后的 SymPy 表达式。

    Examples:
        >>> simplify("(x**2 - 1)/(x - 1)")
        x + 1
    """
    try:
        return sp.simplify(parse_expression(text))
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"化简失败：{exc}") from exc


def expand(text: str) -> sp.Expr:
    """展开表达式。

    Examples:
        >>> expand("(x + 1)**2")
        x**2 + 2*x + 1
    """
    try:
        return sp.expand(parse_expression(text))
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"展开失败：{exc}") from exc


def factor(text: str) -> sp.Expr:
    """因式分解。

    Examples:
        >>> factor("x**2 - 1")
        (x - 1)*(x + 1)
    """
    try:
        return sp.factor(parse_expression(text))
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"因式分解失败：{exc}") from exc


def solve(text: str, symbol: str | None = None) -> list[sp.Expr]:
    """解方程（或表达式 = 0），返回解列表。

    Args:
        text: 方程（含 ``=``）或表达式（视为 ``=0``）。
        symbol: 求解变量名，缺省自动取唯一自由符号。

    Returns:
        解的列表。

    Raises:
        CalculationError: 无法求解或变量歧义。

    Examples:
        >>> solve("x**2 - 5*x + 6 = 0")
        [2, 3]
    """
    try:
        if "=" in text:
            eq = parse_equation(text)
            expr = eq.lhs - eq.rhs
        else:
            expr = parse_expression(text)
        sym = _resolve_symbol(expr, symbol)
        solutions = sp.solve(expr, sym)
        return sorted(solutions, key=lambda s: sp.default_sort_key(s))
    except CalculationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise CalculationError(f"解方程失败：{exc}") from exc


def factor_or_roots(text: str, symbol: str | None = None) -> dict[str, object]:
    """同时返回因式分解与根（便于展示）。"""
    expr = parse_expression(text) if "=" not in text else (
        parse_equation(text).lhs - parse_equation(text).rhs
    )
    sym = _resolve_symbol(expr, symbol)
    return {
        "factored": sp.factor(expr),
        "roots": sp.solve(expr, sym),
    }


def _resolve_symbol(expr: sp.Expr, symbol: str | None) -> sp.Symbol:
    if symbol is not None:
        return sp.Symbol(symbol)
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    if len(syms) == 1:
        return syms[0]
    if not syms:
        raise CalculationError("表达式不含变量，无法求解。修复建议：检查方程是否含未知数。")
    # 多变量时优先选 x
    for candidate in syms:
        if candidate.name == "x":
            return candidate
    raise CalculationError(
        f"表达式含多个变量 {[s.name for s in syms]}，请指定求解变量 symbol。"
    )
