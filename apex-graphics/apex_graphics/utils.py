"""绘图工具：表达式解析、数值采样、关键点求解、渐近线检测。"""

from __future__ import annotations

import numpy as np
import sympy as sp
from apex_math import parse_expression
from apex_math.exceptions import ParseError

from .exceptions import PlotError
from .models import Asymptote, KeyPoint, KeyPointType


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
    expr: sp.Expr,
    sym: sp.Symbol,
    x_min: float,
    x_max: float,
    n: int = 800,  # 更密集采样 => 更平滑曲线
    *,
    detect_asymptotes: bool = False,
) -> tuple[np.ndarray, np.ndarray, list[float]]:
    """在区间上数值采样，自动断开 NaN 缺口。

    通过插入额外采样点靠近间断点来更精确地断开曲线。

    Args:
        expr: 表达式。
        sym: 自变量。
        x_min, x_max: 区间。
        n: 采样点数（默认 800 保证平滑）。
        detect_asymptotes: 是否尝试检测并返回垂直渐近线位置。

    Returns:
        ``(xs, ys, asymptote_xs)`` — xs 和 ys 为 numpy 数组，
        asymptote_xs 为垂直渐近线 x 值列表。
    """
    # 基础均匀采样
    xs = np.linspace(x_min, x_max, n)
    try:
        func = sp.lambdify(sym, expr, modules=["numpy"])
    except Exception as exc:
        raise PlotError(f"表达式无法数值化：{exc}") from exc

    asymptote_xs: list[float] = []

    with np.errstate(all="ignore"):
        try:
            ys = func(xs)
            ys = np.asarray(ys, dtype=float)
            if ys.ndim == 0:
                ys = np.full_like(xs, float(ys))
        except Exception:
            ys = np.array([_safe_point(func, x) for x in xs])

    # 标记非有限值为 NaN
    finite_mask = np.isfinite(ys)
    ys = np.where(finite_mask, ys, np.nan)

    if detect_asymptotes:
        # 在 NaN 区域周围插入额外采样点以精确定位渐近线
        nan_starts = np.where(np.diff(np.isnan(ys).astype(int)) == 1)[0]
        nan_ends = np.where(np.diff(np.isnan(ys).astype(int)) == -1)[0]

        insertions: list[tuple[float, int]] = []  # (x_value, insert_after_idx)
        for start_idx in nan_starts:
            if start_idx > 0 and start_idx + 1 < len(xs):
                # 在 NaN 边界周围密集采样
                gap_lo = xs[start_idx]
                gap_hi = xs[min(start_idx + 2, len(xs) - 1)]
                gap_center = (gap_lo + gap_hi) / 2
                asymptote_xs.append(round(gap_center, 6))
                # 插入细化采样点
                for scale in [0.99, 0.999, 0.9999]:
                    insertions.append((gap_lo + scale * (gap_center - gap_lo), start_idx))
                    if gap_hi < gap_center:
                        break

        # 构建最终 xs/ys（含插入点）
        if insertions:
            insertions.sort(key=lambda t: t[1])
            all_xs = list(xs)
            all_ys = list(ys)
            offset = 0
            for x_val, after_idx in insertions:
                idx = after_idx + offset + 1
                all_xs.insert(idx, x_val)
                y_val = _safe_point(func, x_val)
                all_ys.insert(idx, y_val if np.isfinite(y_val) else np.nan)
                offset += 1
            xs = np.array(all_xs)
            ys = np.array(all_ys)

    return xs, ys, asymptote_xs


def _safe_point(func, x: float) -> float:
    try:
        v = complex(func(x))
        if abs(v.imag) > 1e-9:
            return float("nan")
        return v.real
    except Exception:
        return float("nan")


def find_key_points(
    expr: sp.Expr, sym: sp.Symbol, x_min: float, x_max: float,
    *,
    find_inflection: bool = True,
) -> list[KeyPoint]:
    """求函数在区间内的关键点：零点、极值点、y 轴截距、拐点。

    所有求解都在 try 中进行，失败时跳过该类点，保证绘图不被打断。
    """
    points: list[KeyPoint] = []
    in_range = lambda v: x_min - 1e-9 <= v <= x_max + 1e-9

    # ── y 轴截距 ──
    if in_range(0):
        y0 = _eval(expr, sym, 0)
        if y0 is not None:
            points.append(KeyPoint(0.0, y0, KeyPointType.Y_INTERCEPT,
                                   f"(0, {y0:.2f})"))

    # ── 零点 ──
    for root in _real_solutions(expr, sym):
        if in_range(root):
            points.append(KeyPoint(root, 0.0, KeyPointType.ZERO,
                                   f"x={root:.2f}"))

    # ── 极值点（一阶导为 0，二阶导判正负）──
    try:
        deriv = sp.diff(expr, sym)
        for crit in _real_solutions(deriv, sym):
            if not in_range(crit):
                continue
            y = _eval(expr, sym, crit)
            if y is None:
                continue
            second = _eval(sp.diff(deriv, sym), sym, crit)
            if second is None:
                continue
            if abs(second) < 1e-9:
                # 可能是驻点/拐点混合，高精度检查
                third = _eval(sp.diff(deriv, sym, 2), sym, crit)
                if third and abs(third) > 1e-6:
                    # 三阶导非零 => 临界拐点
                    points.append(KeyPoint(crit, y, KeyPointType.INFLECTION,
                                           f"拐点 ({crit:.2f}, {y:.2f})"))
                continue
            kind = KeyPointType.EXTREMUM_MIN if second > 0 else KeyPointType.EXTREMUM_MAX
            points.append(KeyPoint(crit, y, kind,
                                   f"{kind.value} ({crit:.2f}, {y:.2f})"))
    except Exception:
        pass

    # ── 拐点（二阶导为 0 且三阶导非零）──
    if find_inflection:
        try:
            second_deriv = sp.diff(expr, sym, 2)
            for ip in _real_solutions(second_deriv, sym):
                if not in_range(ip):
                    continue
                y_ip = _eval(expr, sym, ip)
                if y_ip is None:
                    continue
                third = _eval(sp.diff(second_deriv, sym), sym, ip)
                if third is None or abs(third) < 1e-9:
                    continue
                # 排除已在极值点中的重复
                if not any(abs(p.x - ip) < 1e-6 and abs(p.y - y_ip) < 1e-6
                           for p in points if p.kind == KeyPointType.INFLECTION):
                    points.append(KeyPoint(ip, y_ip, KeyPointType.INFLECTION,
                                           f"拐点 ({ip:.2f}, {y_ip:.2f})"))
        except Exception:
            pass

    return points


def find_asymptotes(
    expr: sp.Expr, sym: sp.Symbol, x_min: float, x_max: float,
) -> list[Asymptote]:
    """检测函数在区间内的渐近线。

    Returns:
        渐近线列表（垂直+水平+斜）。
    """
    asymptotes: list[Asymptote] = []

    # ── 垂直渐近线（分母零点）──
    try:
        if isinstance(expr, sp.Rational) or expr.has(sp.Pow):
            pass
        # 将表达式转为有理形式求分母零点
        numer, denom = sp.fraction(expr)
        if denom != 1:
            for root in _real_solutions(denom, sym):
                if x_min - 1e-9 <= root <= x_max + 1e-9:
                    asymptotes.append(Asymptote("vertical", root,
                                                label=f"x = {root:.2f}"))
    except Exception:
        pass

    # ── 水平渐近线 ──
    try:
        limit_pos_inf = sp.limit(expr, sym, sp.oo)
        if limit_pos_inf.is_finite:
            asymptotes.append(Asymptote("horizontal", float(limit_pos_inf),
                                        label=f"y = {float(limit_pos_inf):.2f} (x→+∞)"))
        limit_neg_inf = sp.limit(expr, sym, -sp.oo)
        if limit_neg_inf.is_finite and abs(float(limit_neg_inf) - float(limit_pos_inf)) < 1e-9:
            pass  # 不发散，已在上面加了
        elif limit_neg_inf.is_finite:
            asymptotes.append(Asymptote("horizontal", float(limit_neg_inf),
                                        label=f"y = {float(limit_neg_inf):.2f} (x→-∞)"))
    except Exception:
        pass

    # ── 斜渐近线 ──
    try:
        for direction, dir_sign in [("+∞", sp.oo), ("-∞", -sp.oo)]:
            m = sp.limit(expr / sym, sym, dir_sign)
            if m.is_finite and float(m) != 0:
                b = sp.limit(expr - m * sym, sym, dir_sign)
                if b.is_finite:
                    asymptotes.append(Asymptote("slant", float(b),
                                                slope=float(m),
                                                intercept=float(b),
                                                label=f"y = {float(m):.2f}x + {float(b):.2f}"))
    except Exception:
        pass

    return asymptotes


def _real_solutions(expr: sp.Expr, sym: sp.Symbol) -> list[float]:
    """求解表达式的实数根。"""
    try:
        sols = sp.solve(expr, sym)
    except Exception:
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
    except Exception:
        return None


def auto_range(
    points: list[KeyPoint],
    default: tuple[float, float] = (-10, 10),
) -> tuple[float, float]:
    """根据关键点自动推荐 x 范围。"""
    xs = [p.x for p in points]
    if not xs:
        return default
    lo, hi = min(xs), max(xs)
    if lo == hi:
        return (lo - 5, hi + 5)
    margin = (hi - lo) * 0.5 + 1
    return (lo - margin, hi + margin)


def detect_piecewise(expr: sp.Expr, sym: sp.Symbol) -> list[dict]:
    """检测分段函数并返回各段信息。

    通过检查 Piecewise 或 Abs/floor/ceiling/sign 等函数。
    """
    pieces: list[dict] = []
    if isinstance(expr, sp.Piecewise):
        for e, cond in expr.args:
            pieces.append({
                "expression": str(e),
                "condition": str(cond),
            })
    elif expr.has(sp.Abs):
        # |f(x)| = f(x) when f(x)>=0 else -f(x)
        inner = expr.args[0] if hasattr(expr, 'args') and expr.args else None
        if inner:
            pieces.append({"expression": str(inner), "condition": f"{inner} >= 0"})
            pieces.append({"expression": str(-inner), "condition": f"{inner} < 0"})
    return pieces
