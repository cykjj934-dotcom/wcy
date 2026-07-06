"""绘图工具：表达式解析、数值采样、关键点求解。"""

from __future__ import annotations

import numpy as np
import sympy as sp
from apex_math import parse_expression
from apex_math.exceptions import ParseError

from .exceptions import PlotError
from .models import KeyPoint, KeyPointType


def to_expr(expr: str | sp.Expr) -> sp.Expr:
    """把字符串/LaTeX 解析为 SymPy 表达式（复用 apex-math 解析器）。"""
    if isinstance(expr, sp.Basic):
        return expr  # type: ignore[return-value]
    try:
        return parse_expression(str(expr))
    except ParseError as exc:
        raise PlotError(f"无法解析表达式：{expr!r}（{exc}）") from exc


def main_symbol(expr: sp.Expr) -> sp.Symbol:
    """返回表达式的主变量（优先 x，否则首个自由符号，无则 x）。"""
    syms = sorted(expr.free_symbols, key=lambda s: s.name)
    if not syms:
        return sp.Symbol("x")
    for s in syms:
        if s.name == "x":
            return s
    return syms[0]


def sample(
    expr: sp.Expr, sym: sp.Symbol, x_min: float, x_max: float, n: int = 400
) -> tuple[np.ndarray, np.ndarray]:
    """在区间上数值采样，返回 ``(xs, ys)``；无定义点设为 NaN（matplotlib 自动断开）。

    Args:
        expr: 表达式。
        sym: 自变量。
        x_min, x_max: 区间。
        n: 采样点数。

    Returns:
        ``(xs, ys)`` numpy 数组。

    Raises:
        PlotError: 表达式无法数值化。
    """
    xs = np.linspace(x_min, x_max, n)
    try:
        func = sp.lambdify(sym, expr, modules=["numpy"])
    except Exception as exc:  # noqa: BLE001
        raise PlotError(f"表达式无法数值化：{exc}") from exc
    with np.errstate(all="ignore"):
        try:
            ys = func(xs)
            ys = np.asarray(ys, dtype=float)
            if ys.ndim == 0:  # 常函数
                ys = np.full_like(xs, float(ys))
        except Exception:
            # 逐点求值兜底。
            ys = np.array([_safe_point(func, x) for x in xs])
    # 非有限值置 NaN。
    ys = np.where(np.isfinite(ys), ys, np.nan)
    return xs, ys


def _safe_point(func, x: float) -> float:
    try:
        v = complex(func(x))
        if abs(v.imag) > 1e-9:
            return float("nan")
        return v.real
    except Exception:  # noqa: BLE001
        return float("nan")


def find_key_points(
    expr: sp.Expr, sym: sp.Symbol, x_min: float, x_max: float
) -> list[KeyPoint]:
    """求函数在区间内的关键点：零点、极值点、y 轴截距。

    所有求解都在 try 中进行，失败时跳过该类点，保证绘图不被打断。
    """
    points: list[KeyPoint] = []
    in_range = lambda v: x_min - 1e-9 <= v <= x_max + 1e-9  # noqa: E731

    # y 轴截距。
    if in_range(0):
        y0 = _eval(expr, sym, 0)
        if y0 is not None:
            points.append(KeyPoint(0.0, y0, KeyPointType.Y_INTERCEPT, f"(0, {y0:.2f})"))

    # 零点。
    for root in _real_solutions(expr, sym):
        if in_range(root):
            points.append(KeyPoint(root, 0.0, KeyPointType.ZERO, f"零点 x={root:.2f}"))

    # 极值点（一阶导为 0）。
    try:
        deriv = sp.diff(expr, sym)
        for crit in _real_solutions(deriv, sym):
            if not in_range(crit):
                continue
            y = _eval(expr, sym, crit)
            if y is None:
                continue
            second = _eval(sp.diff(deriv, sym), sym, crit)
            if second is None or abs(second) < 1e-9:
                continue
            kind = KeyPointType.EXTREMUM_MIN if second > 0 else KeyPointType.EXTREMUM_MAX
            points.append(KeyPoint(crit, y, kind, f"{kind.value} ({crit:.2f}, {y:.2f})"))
    except Exception:  # noqa: BLE001
        pass

    return points


def _real_solutions(expr: sp.Expr, sym: sp.Symbol) -> list[float]:
    try:
        sols = sp.solve(expr, sym)
    except Exception:  # noqa: BLE001
        return []
    out: list[float] = []
    for s in sols:
        try:
            val = complex(s.evalf())
            if abs(val.imag) < 1e-9:
                out.append(round(val.real, 6))
        except (TypeError, ValueError):
            continue
    return out


def _eval(expr: sp.Expr, sym: sp.Symbol, x: float) -> float | None:
    try:
        v = complex(expr.subs(sym, x).evalf())
        if abs(v.imag) > 1e-9 or not np.isfinite(v.real):
            return None
        return round(v.real, 6)
    except Exception:  # noqa: BLE001
        return None


def auto_range(points: list[KeyPoint], default: tuple[float, float] = (-10, 10)) -> tuple[float, float]:
    """根据关键点自动推荐 x 范围。"""
    xs = [p.x for p in points]
    if not xs:
        return default
    lo, hi = min(xs), max(xs)
    if lo == hi:
        return (lo - 5, hi + 5)
    margin = (hi - lo) * 0.5 + 1
    return (lo - margin, hi + margin)
