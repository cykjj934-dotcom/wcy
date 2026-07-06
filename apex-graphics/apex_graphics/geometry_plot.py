"""解析几何图形：直线、圆、椭圆、抛物线、向量。"""

from __future__ import annotations

import numpy as np

from ._backend import plt
from .exceptions import PlotError
from .models import PlotResult


def _new_axes(title: str):
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.axhline(0, color="#888", linewidth=0.8)
    ax.axvline(0, color="#888", linewidth=0.8)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_title(title)
    return fig, ax


def plot_circle(
    center: tuple[float, float] = (0.0, 0.0), radius: float = 1.0, *, title: str | None = None
) -> PlotResult:
    """绘制圆，并标注圆心。

    Examples:
        >>> r = plot_circle((1, 2), 3)
        >>> r.close()
    """
    if radius <= 0:
        raise PlotError("半径必须为正数。")
    fig, ax = _new_axes(title or f"圆 (x-{center[0]})²+(y-{center[1]})²={radius}²")
    theta = np.linspace(0, 2 * np.pi, 360)
    ax.plot(center[0] + radius * np.cos(theta), center[1] + radius * np.sin(theta),
            color="#1D3557", linewidth=2)
    ax.scatter([center[0]], [center[1]], color="#E63946", zorder=5)
    ax.annotate("圆心", center, textcoords="offset points", xytext=(6, 6), fontsize=9)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {"center": center, "radius": radius})


def plot_ellipse(
    a: float, b: float, center: tuple[float, float] = (0.0, 0.0), *, title: str | None = None
) -> PlotResult:
    """绘制椭圆 x²/a² + y²/b² = 1，标注焦点与顶点。

    Args:
        a: 长半轴（x 方向）。
        b: 短半轴（y 方向）。
        center: 中心。

    Returns:
        :class:`PlotResult`，meta 含焦点、离心率。
    """
    if a <= 0 or b <= 0:
        raise PlotError("半轴长度必须为正数。")
    fig, ax = _new_axes(title or f"椭圆 x²/{a}² + y²/{b}² = 1")
    theta = np.linspace(0, 2 * np.pi, 360)
    cx, cy = center
    ax.plot(cx + a * np.cos(theta), cy + b * np.sin(theta), color="#1D3557", linewidth=2)

    major, minor = max(a, b), min(a, b)
    c = float(np.sqrt(major**2 - minor**2))
    foci = [(cx + c, cy), (cx - c, cy)] if a >= b else [(cx, cy + c), (cx, cy - c)]
    for f in foci:
        ax.scatter([f[0]], [f[1]], color="#E63946", zorder=5)
    ax.annotate("焦点", foci[0], textcoords="offset points", xytext=(6, 6), fontsize=9)
    fig.tight_layout()
    eccentricity = round(c / major, 4)
    return PlotResult(
        fig, [], ax.get_title(),
        {"foci": foci, "eccentricity": eccentricity, "a": a, "b": b},
    )


def plot_parabola(
    p: float, *, horizontal: bool = False, x_range: tuple[float, float] = (-10, 10),
    title: str | None = None,
) -> PlotResult:
    """绘制抛物线，标注焦点。

    Args:
        p: 参数 p（焦准距），方程为 y²=2px（horizontal）或 x²=2py。
        horizontal: True 为 y²=2px（开口向右），False 为 x²=2py（开口向上）。
        x_range: 取值范围。

    Returns:
        :class:`PlotResult`。
    """
    if p == 0:
        raise PlotError("参数 p 不能为 0。")
    fig, ax = _new_axes(title or ("抛物线 y²=2px" if horizontal else "抛物线 x²=2py"))
    t = np.linspace(x_range[0], x_range[1], 400)
    if horizontal:
        y = t
        x = y**2 / (2 * p)
        focus = (p / 2, 0.0)
    else:
        x = t
        y = x**2 / (2 * p)
        focus = (0.0, p / 2)
    ax.plot(x, y, color="#1D3557", linewidth=2)
    ax.scatter([focus[0]], [focus[1]], color="#E63946", zorder=5)
    ax.annotate("焦点", focus, textcoords="offset points", xytext=(6, 6), fontsize=9)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {"focus": focus, "p": p})


def plot_line(
    *,
    slope: float | None = None,
    intercept: float = 0.0,
    points: list[tuple[float, float]] | None = None,
    x_range: tuple[float, float] = (-10, 10),
    title: str | None = None,
) -> PlotResult:
    """绘制直线（斜截式或两点式）。

    Args:
        slope: 斜率 k（与 intercept 配合，y=kx+b）。
        intercept: 截距 b。
        points: 两个点 [(x1,y1),(x2,y2)]，优先于 slope。
        x_range: x 范围。

    Returns:
        :class:`PlotResult`。
    """
    fig, ax = _new_axes(title or "直线")
    xs = np.linspace(x_range[0], x_range[1], 100)
    if points:
        if len(points) < 2:
            raise PlotError("两点式需要 2 个点。")
        (x1, y1), (x2, y2) = points[0], points[1]
        if x1 == x2:  # 垂直线
            ax.axvline(x1, color="#1D3557", linewidth=2)
        else:
            k = (y2 - y1) / (x2 - x1)
            ax.plot(xs, k * (xs - x1) + y1, color="#1D3557", linewidth=2)
        ax.scatter([x1, x2], [y1, y2], color="#E63946", zorder=5)
    elif slope is not None:
        ax.plot(xs, slope * xs + intercept, color="#1D3557", linewidth=2)
    else:
        raise PlotError("请提供 slope 或 points。")
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {})


def plot_vectors(
    vectors: list[tuple[float, float]],
    *,
    origin: tuple[float, float] = (0.0, 0.0),
    labels: list[str] | None = None,
    title: str | None = None,
) -> PlotResult:
    """绘制平面向量（带箭头）。

    Args:
        vectors: 向量列表 [(x,y), ...]。
        origin: 公共起点。
        labels: 各向量标签。

    Returns:
        :class:`PlotResult`。
    """
    if not vectors:
        raise PlotError("至少提供一个向量。")
    fig, ax = _new_axes(title or "平面向量")
    palette = ["#E63946", "#2A9D8F", "#264653", "#6A4C93"]
    for i, (vx, vy) in enumerate(vectors):
        ax.quiver(
            origin[0], origin[1], vx, vy, angles="xy", scale_units="xy", scale=1,
            color=palette[i % len(palette)], width=0.008,
        )
        lbl = labels[i] if labels and i < len(labels) else f"v{i+1}"
        ax.annotate(lbl, (origin[0] + vx, origin[1] + vy),
                    textcoords="offset points", xytext=(6, 6), fontsize=9)
    all_x = [origin[0]] + [origin[0] + v[0] for v in vectors]
    all_y = [origin[1]] + [origin[1] + v[1] for v in vectors]
    pad = 1
    ax.set_xlim(min(all_x) - pad, max(all_x) + pad)
    ax.set_ylim(min(all_y) - pad, max(all_y) + pad)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {"count": len(vectors)})
