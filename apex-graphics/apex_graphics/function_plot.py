"""函数图像生成 — 专业数学渲染引擎。

特性：
- 专业深色/浅色主题（Desmos/Brilliant 风格）
- 自动检测垂直渐近线并虚线绘制
- 标注零点、极值点、拐点、截距
- 支持分段函数、隐函数（f(x,y)=0 via contour）
- 多函数对比 + 图例
- 高 DPI（150+）、抗锯齿、tight layout
"""

from __future__ import annotations

import numpy as np
import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application

from ._backend import apex_style, get_apex_color, get_curve_color, plt
from .models import Asymptote, KeyPoint, KeyPointType, OutputFormat, PlotMetadata, PlotResult
from .adaptive_sample import adaptive_sample
from .utils import (
    auto_range,
    detect_piecewise,
    find_asymptotes,
    find_key_points,
    main_symbol,
    sample,
    to_expr,
)

# 关键点颜色映射
_KEY_COLORS = {
    KeyPointType.ZERO: "#e74c3c",
    KeyPointType.EXTREMUM_MAX: "#2ecc71",
    KeyPointType.EXTREMUM_MIN: "#3b8dd8",
    KeyPointType.Y_INTERCEPT: "#f39c12",
    KeyPointType.INFLECTION: "#9b59b6",
    KeyPointType.X_INTERCEPT: "#e74c3c",
}


def plot_function(
    expr: str | sp.Expr,
    *,
    x_range: tuple[float, float] | None = None,
    y_range: tuple[float, float] | None = None,
    mark_key_points: bool = True,
    detect_asymptotes: bool = True,
    title: str | None = None,
    label: str | None = None,
    samples: int = 800,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制单个函数图像，专业级渲染。

    Args:
        expr: 函数表达式（str/LaTeX/SymPy）。
        x_range: x 范围；缺省按关键点自动推断。
        y_range: y 范围；缺省自动。
        mark_key_points: 是否标注零点/极值/拐点/截距。
        detect_asymptotes: 是否自动检测渐近线。
        title: 图标题。
        label: 曲线图例标签。
        samples: 采样点数（默认 800 保证平滑）。
        dark: 深色主题。
        dpi: 输出 DPI。

    Returns:
        :class:`PlotResult`，含元数据。
    """
    e = to_expr(expr)
    sym = main_symbol(e)

    # ── 应用专业样式 ──
    with apex_style(dark=dark, dpi=dpi):
        # 关键点
        probe_lo, probe_hi = x_range or (-10, 10)
        key_points = find_key_points(e, sym, probe_lo, probe_hi) if mark_key_points else []
        if x_range is None:
            x_range = auto_range(key_points)
            key_points = find_key_points(e, sym, *x_range) if mark_key_points else []

        # 渐近线检测
        asymptotes: list[Asymptote] = []
        if detect_asymptotes:
            asymptotes = find_asymptotes(e, sym, *x_range)

        # 采样（自适应递归细分：相对挠度终止 + 解析极点断线 + 稳健视野截断）
        xs, ys, va_xs = adaptive_sample(e, sym, x_range[0], x_range[1])

        # 稳健 y 视野：未显式指定 y_range 时按有限采样值 + 关键点决定，
        # 并保证 y=0 轴可见（此前吃 matplotlib 自动缩放，含极点函数被撑爆）。
        if y_range is None:
            fin = ys[np.isfinite(ys)]
            if fin.size >= 8:
                lo_q = float(np.percentile(fin, 2))
                hi_q = float(np.percentile(fin, 98))
                for kp in key_points:
                    lo_q, hi_q = min(lo_q, kp.y), max(hi_q, kp.y)
                lo_q, hi_q = min(lo_q, 0.0), max(hi_q, 0.0)
                span = max(hi_q - lo_q, 1e-6)
                y_range = (lo_q - span * 0.08, hi_q + span * 0.08)

        # 创建画布
        fig, ax = plt.subplots(figsize=(8, 5.5))
        ax.set_facecolor(get_apex_color("axes_bg"))

        # ── 绘制渐近线（垂直：虚线）──
        _va_label_y = (y_range[1] * 0.9 if y_range
                       else (float(np.nanmax(ys)) * 0.85 if np.isfinite(ys).any() else 5.0))
        for va in asymptotes + [Asymptote("vertical", vx, label=f"x={vx:.2f}")
                                 for vx in va_xs
                                 if not any(abs(a.value - vx) < 1e-6
                                            for a in asymptotes if a.type == "vertical")]:
            if va.type == "vertical":
                ax.axvline(va.value, color=get_apex_color("text_dim"),
                           linestyle="--", linewidth=1.2, alpha=0.6)
                ax.annotate(va.label,
                            (va.value + (x_range[1] - x_range[0]) * 0.01, _va_label_y),
                            color=get_apex_color("text_dim"), fontsize=10,
                            rotation=90, va="top")
            elif va.type == "horizontal":
                ax.axhline(va.value, color=get_apex_color("text_dim"),
                           linestyle="--", linewidth=1.2, alpha=0.6)

        # ── 主曲线 ──
        curve_color = get_curve_color(0)
        ax.plot(xs, ys, color=curve_color, linewidth=2.5, zorder=3,
                label=label or _pretty(e), antialiased=True)

        # ── 零线 ──
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)

        # ── 坐标轴装饰 ──
        _decorate_axes(ax, x_range, y_range, dark=dark)

        # ── 关键点标注 ──
        if mark_key_points:
            _annotate_points(ax, key_points, dark=dark)

        # ── 填充曲线下方（subtle）──
        try:
            y_clean = np.nan_to_num(ys, nan=0.0)
            ax.fill_between(xs, y_clean, 0, color=curve_color, alpha=0.05, zorder=2)
        except Exception:
            pass

        # ── 标题与图例 ──
        ax.set_title(title or f"y = {_pretty(e)}", pad=16)
        if label:
            ax.legend(loc="best", fontsize=10, framealpha=0.85)

        fig.tight_layout(pad=1.2)

        # ── 构建元数据 ──
        metadata = PlotMetadata(
            expression=str(e),
            x_range=x_range,
            y_range=y_range,
            key_points=[{"x": kp.x, "y": kp.y, "kind": kp.kind.value, "label": kp.label}
                        for kp in key_points],
            asymptotes=[{"type": a.type, "value": a.value, "label": a.label}
                        for a in asymptotes],
            piece_count=1,
        )

        result = PlotResult(fig, key_points, ax.get_title(), {"expr": str(e)}, metadata=metadata)

    return result


def plot_functions(
    exprs: list[str | sp.Expr],
    *,
    x_range: tuple[float, float] = (-10, 10),
    y_range: tuple[float, float] | None = None,
    title: str = "函数对比",
    labels: list[str] | None = None,
    samples: int = 800,
    dark: bool = True,
    dpi: int = 200,
    grid: bool = True,
) -> PlotResult:
    """在同一坐标系绘制多个函数用于对比。

    Args:
        exprs: 表达式列表。
        x_range: 公共 x 范围。
        y_range: y 范围。
        title: 标题。
        labels: 各曲线图例。
        samples: 采样点数。
        dark: 深色主题。
        dpi: 输出 DPI。
        grid: 显示网格。

    Returns:
        :class:`PlotResult`。
    """
    if not exprs:
        from .exceptions import PlotError
        raise PlotError("没有要绘制的函数。修复建议：至少提供一个表达式。")

    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=(8, 5.5))
        ax.set_facecolor(get_apex_color("axes_bg"))

        for i, expr in enumerate(exprs):
            e = to_expr(expr)
            sym = main_symbol(e)
            # 自适应细分采样（替代旧 uniform linspace）
            xs, ys, _ = adaptive_sample(e, sym, x_range[0], x_range[1])
            lbl = labels[i] if labels and i < len(labels) else _pretty(e)
            color = get_curve_color(i)
            ax.plot(xs, ys, label=lbl, color=color, linewidth=2.5,
                    zorder=3, antialiased=True)

        # 零线
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)

        _decorate_axes(ax, x_range, y_range, dark=dark, grid=grid)
        ax.set_title(title, pad=16)
        ax.legend(loc="best", fontsize=10, framealpha=0.85)
        fig.tight_layout(pad=1.2)

    return PlotResult(fig, [], title, {"count": len(exprs)})


def plot_implicit(
    expr_str: str,
    *,
    x_range: tuple[float, float] = (-5, 5),
    y_range: tuple[float, float] | None = None,
    samples: int = 400,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制隐函数 f(x,y)=0 的图像（等高线法）。

    Args:
        expr_str: 表达式（其中含 x, y 变量，如 "x**2 + y**2 - 1"）。
        x_range: x 范围。
        y_range: y 范围（默认同 x_range）。
        samples: 每维采样点数。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。

    Returns:
        :class:`PlotResult`。
    """
    if y_range is None:
        y_range = x_range

    with apex_style(dark=dark, dpi=dpi):
        e = parse_expr(
            str(expr_str),
            transformations=(standard_transformations + (implicit_multiplication_application,)),
        )
        x_sym = sp.Symbol("x")
        y_sym = sp.Symbol("y")

        xs = np.linspace(x_range[0], x_range[1], samples)
        ys = np.linspace(y_range[0], y_range[1], samples)
        X, Y = np.meshgrid(xs, ys)

        func = sp.lambdify((x_sym, y_sym), e, modules=["numpy"])
        Z = func(X, Y)

        fig, ax = plt.subplots(figsize=(7, 7))
        ax.set_facecolor(get_apex_color("axes_bg"))

        # 等高线 at level=0
        ax.contour(X, Y, Z, levels=[0], colors=[get_curve_color(0)],
                   linewidths=2.5, zorder=3)
        ax.contourf(X, Y, Z, levels=[-1e-6, 1e-6], colors=[get_curve_color(0)],
                    alpha=0.08, zorder=2)

        # 零线
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)

        _decorate_axes(ax, x_range, y_range, dark=dark)
        ax.set_aspect("equal", adjustable="datalim")
        ax.set_title(title or f"f(x,y) = {str(expr_str)}", pad=16)
        fig.tight_layout(pad=1.2)

    return PlotResult(fig, [], ax.get_title(), {"expr": str(expr_str), "implicit": True})


def plot_piecewise(
    definitions: list[tuple[str | sp.Expr, str]],
    *,
    x_range: tuple[float, float] = (-10, 10),
    y_range: tuple[float, float] | None = None,
    colors: list[str] | None = None,
    title: str | None = None,
    samples: int = 500,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制分段函数。

    Args:
        definitions: [(表达式, 条件区间), ...]
                     条件如 "(x < 0)"、"(x >= 0)"。
        x_range: 整体 x 范围。
        y_range: y 范围。
        colors: 各段颜色。
        title: 标题。
        samples: 采样点数。
        dark: 深色主题。
        dpi: 输出 DPI。

    Returns:
        :class:`PlotResult`。
    """
    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=(8, 5.5))
        ax.set_facecolor(get_apex_color("axes_bg"))

        all_key_points: list[KeyPoint] = []

        for i, (expr_str, cond_str) in enumerate(definitions):
            e = to_expr(expr_str)
            sym = main_symbol(e)
            color = colors[i] if colors and i < len(colors) else get_curve_color(i)

            # 解析条件区间（含端点开闭：x<0 与 x≤0 必须画出不同的端点圈）
            cond_lo, cond_hi, lo_closed, hi_closed = _parse_condition(cond_str, x_range)

            # 采样
            n_local = max(50, int(samples * (cond_hi - cond_lo) / (x_range[1] - x_range[0])))
            xs = np.linspace(cond_lo, cond_hi, n_local)
            try:
                func = sp.lambdify(sym, e, modules=["numpy"])
                ys = func(xs)
                ys = np.asarray(ys, dtype=float)
            except Exception:
                func = sp.lambdify(sym, e, modules=["numpy"])
                ys = np.array([_safe_point(func, x) for x in xs])
            ys = np.where(np.isfinite(ys), ys, np.nan)

            lbl = _pretty(e)
            ax.plot(xs, ys, color=color, linewidth=2.5, zorder=3,
                    label=lbl, antialiased=True)

            # 端点开闭圈（教材语义：实心=取到，空心=取不到）。
            # 只画条件里显式给出的边界（±∞ 侧/画布边缘不画）。
            for bx, closed, is_bound in ((cond_lo, lo_closed, cond_lo > x_range[0] + 1e-9),
                                         (cond_hi, hi_closed, cond_hi < x_range[1] - 1e-9)):
                if not is_bound:
                    continue
                by = _safe_point(func, bx)
                if not np.isfinite(by):
                    continue
                ax.scatter([bx], [by], s=42, zorder=9,
                           facecolors=color if closed else get_apex_color("axes_bg"),
                           edgecolors=color, linewidths=1.6)

            # 检测区间内关键点
            try:
                kps = find_key_points(e, sym, cond_lo, cond_hi)
                all_key_points.extend(kps)
            except Exception:
                pass

        # 零线
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)

        _decorate_axes(ax, x_range, y_range, dark=dark)
        _annotate_points(ax, all_key_points, dark=dark)
        ax.set_title(title or "分段函数", pad=16)
        if len(definitions) > 1:
            ax.legend(loc="best", fontsize=10, framealpha=0.85)
        fig.tight_layout(pad=1.2)

    return PlotResult(fig, all_key_points, ax.get_title(),
                      {"definitions": len(definitions), "piecewise": True})


# ── 内部辅助函数 ──────────────────────────────────────────────

def _decorate_axes(
    ax, x_range, y_range, *, dark: bool = True, grid: bool = True,
) -> None:
    """设置坐标轴：范围、网格、刻度样式。"""
    ax.set_xlim(*x_range)
    if y_range:
        ax.set_ylim(*y_range)

    if grid:
        ax.grid(True, linestyle="--", alpha=0.35, linewidth=0.5, zorder=0)
    else:
        ax.grid(False)

    text_color = get_apex_color("text")
    dim_color = get_apex_color("text_dim")

    ax.set_xlabel("x", color=text_color, fontsize=13, labelpad=10)
    ax.set_ylabel("y", color=text_color, fontsize=13, labelpad=10)
    ax.tick_params(colors=dim_color, labelsize=10)


def _annotate_points(ax, points: list[KeyPoint], *, dark: bool = True) -> None:
    """标注关键点（零点/极值/拐点/截距）。"""
    for p in points:
        color = _KEY_COLORS.get(p.kind, "#ffffff")
        marker = {
            KeyPointType.ZERO: "D",
            KeyPointType.EXTREMUM_MAX: "s",
            KeyPointType.EXTREMUM_MIN: "s",
            KeyPointType.Y_INTERCEPT: "o",
            KeyPointType.INFLECTION: "^",
        }.get(p.kind, "o")

        size = 48 if p.kind == KeyPointType.ZERO else 36
        ax.scatter([p.x], [p.y], color=color, zorder=10, s=size,
                   marker=marker, edgecolors="white" if dark else "black",
                   linewidth=1.2)

        # 智能 label 定位（避免压到曲线）
        y_offset = 12 if p.y > 0 else -18
        ax.annotate(
            p.label, (p.x, p.y),
            textcoords="offset points",
            xytext=(8, y_offset),
            fontsize=10.5,
            color=color,
            fontweight="bold",
            bbox=dict(facecolor=get_apex_color("axes_bg"), alpha=0.75,
                      edgecolor="none", pad=1.5),
        )


def _pretty(expr: sp.Expr) -> str:
    return str(expr)


def _parse_condition(
    cond_str: str,
    default_range: tuple[float, float],
) -> tuple[float, float, bool, bool]:
    """解析条件为 ``(lo, hi, lo_closed, hi_closed)``。

    端点开闭是分段函数图的核心信息（连续性/取值归属），旧实现把严格与
    非严格不等号一视同仁，无法画出实心/空心端点圈。
    """
    import re
    cond = cond_str.strip().strip("()").replace("≤", "<=").replace("≥", ">=")
    lo, hi = default_range
    num = r"-?\d+(?:\.\d+)?"
    # 两侧式 a < x < b / a <= x <= b
    m = re.match(rf"^\s*({num})\s*(<=|<)\s*x\s*(<=|<)\s*({num})\s*$", cond)
    if m:
        return (float(m.group(1)), float(m.group(4)),
                m.group(2) == "<=", m.group(3) == "<=")
    # x 在左：x < a → (lo, a)；x > a → (a, hi)
    m = re.match(rf"^\s*x\s*(<=|>=|<|>)\s*({num})\s*$", cond)
    if m:
        val = float(m.group(2))
        op = m.group(1)
        if op in ("<", "<="):
            return (lo, val, False, op == "<=")
        return (val, hi, op == ">=", False)
    # x 在右：a < x → (a, hi)；a > x → (lo, a)
    m = re.match(rf"^\s*({num})\s*(<=|>=|<|>)\s*x\s*$", cond)
    if m:
        val = float(m.group(1))
        op = m.group(2)
        if op in ("<", "<="):
            return (val, hi, op == "<=", False)
        return (lo, val, False, op == ">=")
    nums = re.findall(num, cond)
    if len(nums) >= 2:
        return (float(nums[0]), float(nums[1]), True, True)
    return (lo, hi, False, False)


def _parse_condition_range(
    cond_str: str,
    default_range: tuple[float, float],
) -> tuple[float, float]:
    """兼容旧签名：只要区间不要开闭。"""
    lo, hi, _, _ = _parse_condition(cond_str, default_range)
    return (lo, hi)


def _safe_point(func, x: float) -> float:
    try:
        v = complex(func(x))
        return v.real if abs(v.imag) < 1e-9 else float("nan")
    except Exception:
        return float("nan")


def plot_polar(
    r_expr: str | sp.Expr,
    *,
    theta_range: tuple[float, float] = (0.0, 2 * np.pi),
    title: str | None = None,
    samples: int = 720,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制极坐标曲线 ρ=f(θ)（高考极坐标与参数方程选考题）。

    在直角坐标系中绘制（x=ρcosθ, y=ρsinθ），带极点与极轴标注，
    等比例坐标——圆看起来才是圆。

    Args:
        r_expr: ρ 关于 θ 的表达式（变量名 theta 或 t 均可）。
        theta_range: θ 取值范围。
        title: 标题。
        samples: 采样点数。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    e = to_expr(r_expr)
    syms = sorted(e.free_symbols, key=lambda s: s.name)
    sym = syms[0] if syms else sp.Symbol("theta")

    theta = np.linspace(theta_range[0], theta_range[1], samples)
    try:
        func = sp.lambdify(sym, e, modules=["numpy"])
        r = np.asarray(func(theta), dtype=float)
        if r.ndim == 0:
            r = np.full_like(theta, float(r))
    except Exception:
        func = sp.lambdify(sym, e, modules=["numpy"])
        r = np.array([_safe_point(func, t) for t in theta])
    r = np.where(np.isfinite(r), r, np.nan)

    xs = r * np.cos(theta)
    ys = r * np.sin(theta)

    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.set_facecolor(get_apex_color("axes_bg"))
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.grid(True, linestyle="--", alpha=0.35, linewidth=0.5, zorder=0)
        ax.set_aspect("equal", adjustable="datalim")
        ax.plot(xs, ys, color=get_apex_color("curve_primary"), linewidth=2.5, zorder=3)
        # 极点 O 与极轴（x 正半轴）
        ax.scatter([0], [0], color=get_apex_color("highlight"), s=60, zorder=10)
        ax.annotate("O", (0, 0), textcoords="offset points", xytext=(-12, -14),
                    fontsize=12, fontweight="bold", color=get_apex_color("label"))
        finite = np.isfinite(xs) & np.isfinite(ys)
        x_max = float(np.max(np.abs(xs[finite]))) if finite.any() else 1.0
        ax.annotate("极轴", (x_max * 1.02, 0), fontsize=10,
                    color=get_apex_color("text_dim"))
        ax.set_title(title or f"ρ = {e}", fontsize=14, fontweight="bold", pad=16)
        fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(),
                      {"type": "polar", "expression": str(e)})


def plot_parametric(
    x_expr: str | sp.Expr,
    y_expr: str | sp.Expr,
    *,
    t_range: tuple[float, float] = (0.0, 2 * np.pi),
    title: str | None = None,
    samples: int = 720,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制参数方程曲线 x=f(t), y=g(t)。

    Args:
        x_expr, y_expr: 关于参数（t/theta）的表达式。
        t_range: 参数范围。
        title: 标题。
        samples: 采样点数。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    ex, ey = to_expr(x_expr), to_expr(y_expr)
    syms = sorted(ex.free_symbols | ey.free_symbols, key=lambda s: s.name)
    sym = syms[0] if syms else sp.Symbol("t")

    ts = np.linspace(t_range[0], t_range[1], samples)

    def _vals(e: sp.Expr) -> np.ndarray:
        try:
            func = sp.lambdify(sym, e, modules=["numpy"])
            v = np.asarray(func(ts), dtype=float)
            if v.ndim == 0:
                v = np.full_like(ts, float(v))
        except Exception:
            func = sp.lambdify(sym, e, modules=["numpy"])
            v = np.array([_safe_point(func, t) for t in ts])
        return np.where(np.isfinite(v), v, np.nan)

    xs, ys = _vals(ex), _vals(ey)

    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.set_facecolor(get_apex_color("axes_bg"))
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.grid(True, linestyle="--", alpha=0.35, linewidth=0.5, zorder=0)
        ax.set_aspect("equal", adjustable="datalim")
        ax.plot(xs, ys, color=get_apex_color("curve_primary"), linewidth=2.5, zorder=3)
        ax.set_title(title or f"x={ex}, y={ey}", fontsize=14, fontweight="bold", pad=16)
        ax.set_xlabel("x", fontsize=13, labelpad=10)
        ax.set_ylabel("y", fontsize=13, labelpad=10)
        fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(),
                      {"type": "parametric", "x": str(ex), "y": str(ey)})
