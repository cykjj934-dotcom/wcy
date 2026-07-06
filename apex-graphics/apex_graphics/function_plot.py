"""函数图像生成。

支持基本初等函数、三角/反三角、绝对值、多项式等。自动标注零点、极值点、
y 轴截距，可同时绘制多个函数对比。
"""

from __future__ import annotations

import sympy as sp

from ._backend import plt
from .models import KeyPoint, KeyPointType, PlotResult
from .utils import auto_range, find_key_points, main_symbol, sample, to_expr

_KEY_COLORS = {
    KeyPointType.ZERO: "#E63946",
    KeyPointType.EXTREMUM_MAX: "#2A9D8F",
    KeyPointType.EXTREMUM_MIN: "#264653",
    KeyPointType.Y_INTERCEPT: "#F4A261",
}


def plot_function(
    expr: str | sp.Expr,
    *,
    x_range: tuple[float, float] | None = None,
    y_range: tuple[float, float] | None = None,
    mark_key_points: bool = True,
    title: str | None = None,
    label: str | None = None,
    samples: int = 400,
) -> PlotResult:
    """绘制单个函数图像并标注关键点。

    Args:
        expr: 函数表达式（str/LaTeX/SymPy）。
        x_range: x 范围；缺省按关键点自动推断。
        y_range: y 范围；缺省自动。
        mark_key_points: 是否标注零点/极值/截距。
        title: 图标题。
        label: 曲线图例标签。
        samples: 采样点数。

    Returns:
        :class:`PlotResult`。

    Examples:
        >>> r = plot_function("x**2 - 1")
        >>> len(r.key_points) >= 1
        True
        >>> r.close()
    """
    e = to_expr(expr)
    sym = main_symbol(e)

    # 关键点（先求，便于自动定范围）。
    probe_lo, probe_hi = x_range or (-10, 10)
    key_points = find_key_points(e, sym, probe_lo, probe_hi) if mark_key_points else []
    if x_range is None:
        x_range = auto_range(key_points)
        key_points = find_key_points(e, sym, *x_range) if mark_key_points else []

    xs, ys = sample(e, sym, x_range[0], x_range[1], samples)

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.plot(xs, ys, label=label or _pretty(e), color="#1D3557", linewidth=2)
    _decorate_axes(ax, x_range, y_range)

    if mark_key_points:
        _annotate_points(ax, key_points)

    ax.set_title(title or f"y = {_pretty(e)}")
    ax.legend(loc="best", fontsize=9)
    fig.tight_layout()
    return PlotResult(fig, key_points, ax.get_title(), {"expr": str(e)})


def plot_functions(
    exprs: list[str | sp.Expr],
    *,
    x_range: tuple[float, float] = (-10, 10),
    y_range: tuple[float, float] | None = None,
    title: str = "函数对比",
    labels: list[str] | None = None,
    samples: int = 400,
) -> PlotResult:
    """在同一坐标系绘制多个函数用于对比。

    Args:
        exprs: 表达式列表。
        x_range: 公共 x 范围。
        y_range: y 范围。
        title: 标题。
        labels: 各曲线图例。
        samples: 采样点数。

    Returns:
        :class:`PlotResult`。
    """
    if not exprs:
        from .exceptions import PlotError

        raise PlotError("没有要绘制的函数。修复建议：至少提供一个表达式。")

    fig, ax = plt.subplots(figsize=(7, 5))
    palette = ["#1D3557", "#E63946", "#2A9D8F", "#F4A261", "#6A4C93", "#118AB2"]
    for i, expr in enumerate(exprs):
        e = to_expr(expr)
        sym = main_symbol(e)
        xs, ys = sample(e, sym, x_range[0], x_range[1], samples)
        lbl = labels[i] if labels and i < len(labels) else _pretty(e)
        ax.plot(xs, ys, label=lbl, color=palette[i % len(palette)], linewidth=2)

    _decorate_axes(ax, x_range, y_range)
    ax.set_title(title)
    ax.legend(loc="best", fontsize=9)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"count": len(exprs)})


def _decorate_axes(ax, x_range, y_range) -> None:
    ax.set_xlim(*x_range)
    if y_range:
        ax.set_ylim(*y_range)
    ax.axhline(0, color="#888", linewidth=0.8)
    ax.axvline(0, color="#888", linewidth=0.8)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.set_xlabel("x")
    ax.set_ylabel("y")


def _annotate_points(ax, points: list[KeyPoint]) -> None:
    for p in points:
        color = _KEY_COLORS.get(p.kind, "#000")
        ax.scatter([p.x], [p.y], color=color, zorder=5, s=40)
        ax.annotate(
            p.label, (p.x, p.y), textcoords="offset points", xytext=(6, 6),
            fontsize=8, color=color,
        )


def _pretty(expr: sp.Expr) -> str:
    return str(expr)
