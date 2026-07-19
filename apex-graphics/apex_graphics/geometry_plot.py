"""解析几何图形 — 专业数学渲染。

直线、圆、椭圆、抛物线、向量。
特性：深色主题、顶点/焦点标注、角度弧、边长标注、网格坐标。
"""

from __future__ import annotations

import numpy as np

from ._backend import apex_style, get_apex_color, plt
from .exceptions import PlotError
from .models import PlotResult


def _new_axes(title: str, *, dark: bool = True, dpi: int = 200):
    """创建专业 2D 坐标区。"""
    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=(7, 7))
        ax.set_facecolor(get_apex_color("axes_bg"))
        ax.axhline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.axvline(0, color=get_apex_color("zero_line"), linewidth=0.8, zorder=1)
        ax.grid(True, linestyle="--", alpha=0.35, linewidth=0.5, zorder=0)
        ax.set_aspect("equal", adjustable="datalim")
        ax.set_title(title, fontsize=14, fontweight="bold", pad=16)
        ax.set_xlabel("x", fontsize=13, labelpad=10)
        ax.set_ylabel("y", fontsize=13, labelpad=10)
        ax.tick_params(colors=get_apex_color("text_dim"), labelsize=10)
    return fig, ax


def _annotate_label(ax, pos: tuple[float, float], text: str,
                    color: str | None = None, offset: tuple[float, float] = (8, 8)):
    """统一标注样式。"""
    ax.annotate(
        text, pos, textcoords="offset points",
        xytext=offset, fontsize=12,
        color=color or get_apex_color("label"),
        fontweight="bold",
        bbox=dict(facecolor=get_apex_color("axes_bg"), alpha=0.8,
                 edgecolor="none", pad=2),
    )


def plot_triangle(
    vertices: list[tuple[float, float]],
    *,
    show_labels: bool = True,
    show_side_lengths: bool = True,
    show_angles: bool = False,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制三角形，标注顶点和边长。

    Args:
        vertices: 三个顶点坐标 [(x1,y1), (x2,y2), (x3,y3)]。
        show_labels: 标注顶点名 (A, B, C)。
        show_side_lengths: 标注边长。
        show_angles: 标注角度。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if len(vertices) != 3:
        raise PlotError("需要恰好 3 个顶点。")

    fig, ax = _new_axes(title or "三角形", dark=dark, dpi=dpi)
    v = np.array(vertices)

    # 填充三角形
    ax.fill(v[:, 0], v[:, 1], color=get_apex_color("curve_primary"),
            alpha=0.15, zorder=2)

    # 边
    edge_color = get_apex_color("curve_primary")
    for i in range(3):
        j = (i + 1) % 3
        ax.plot([v[i][0], v[j][0]], [v[i][1], v[j][1]],
                color=edge_color, linewidth=2.5, zorder=3)

    # 顶点
    vertex_labels = ["A", "B", "C"]
    for i, pt in enumerate(v):
        ax.scatter([pt[0]], [pt[1]], color=get_apex_color("highlight"),
                  s=90, zorder=10, edgecolors="white" if dark else "black",
                  linewidth=1.2)
        if show_labels:
            _annotate_label(ax, (pt[0], pt[1]), vertex_labels[i],
                          color=get_apex_color("label"))

    # 边长标注
    if show_side_lengths:
        for i in range(3):
            j = (i + 1) % 3
            mid = (v[i] + v[j]) / 2
            length = float(np.linalg.norm(v[j] - v[i]))
            # 垂直于边的偏移
            edge_vec = v[j] - v[i]
            normal = np.array([-edge_vec[1], edge_vec[0]])
            n_len = float(np.linalg.norm(normal))
            if n_len > 0:
                normal = normal / n_len * 0.4
            _annotate_label(ax, (mid[0] + normal[0], mid[1] + normal[1]),
                          f"{length:.2f}", color=get_apex_color("text_dim"))

    # 角度标注
    if show_angles:
        for i in range(3):
            _draw_angle_arc(ax, v, i, radius=0.5, dark=dark)

    ax.autoscale()
    pad = max(np.ptp(v[:, 0]), np.ptp(v[:, 1])) * 0.15 + 0.5
    ax.set_xlim(v[:, 0].min() - pad, v[:, 0].max() + pad)
    ax.set_ylim(v[:, 1].min() - pad, v[:, 1].max() + pad)
    fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(),
                     {"vertices": vertices, "type": "triangle"})


def _draw_angle_arc(ax, v, idx, radius=0.5, dark=True, color_override=None):
    """在顶点 v[idx] 绘制角度弧。"""
    prev = v[(idx - 1) % 3]
    curr = v[idx]
    nxt = v[(idx + 1) % 3]
    v1 = prev - curr
    v2 = nxt - curr
    angle1 = float(np.arctan2(v1[1], v1[0]))
    angle2 = float(np.arctan2(v2[1], v2[0]))
    # 统一成 CCW 扫角；若扫角超过 π 说明扫到了角的外侧（顶点顺序为顺时针时
    # 必然发生），换方向改画劣弧——三角形内角必 < 180°
    if angle2 < angle1:
        angle2 += 2 * np.pi
    if angle2 - angle1 > np.pi:
        angle1, angle2 = angle2, angle1 + 2 * np.pi
    arc_angles = np.linspace(angle1, angle2, 40)
    arc_x = curr[0] + radius * np.cos(arc_angles)
    arc_y = curr[1] + radius * np.sin(arc_angles)
    color = color_override if color_override is not None else ("#f39c12" if dark else "#d35400")
    ax.plot(arc_x, arc_y, color=color, linewidth=1.5, alpha=0.8, zorder=4)
    # 角度值（扫角经上面规整后必 < 180°）
    angle_deg = np.degrees(angle2 - angle1)
    mid_angle = (angle1 + angle2) / 2
    label_r = radius * 1.4
    ax.annotate(f"{angle_deg:.1f}°",
                (curr[0] + label_r * np.cos(mid_angle),
                 curr[1] + label_r * np.sin(mid_angle)),
                fontsize=10, color=color, fontweight="bold",
                ha="center", va="center")


def plot_circle(
    center: tuple[float, float] = (0.0, 0.0),
    radius: float = 1.0,
    *,
    title: str | None = None,
    show_radius: bool = True,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业圆形，标注圆心与半径。

    Args:
        center: 圆心坐标。
        radius: 半径。
        title: 标题。
        show_radius: 是否画出半径线。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if radius <= 0:
        raise PlotError("半径必须为正数。")
    cx, cy = center
    fig, ax = _new_axes(
        title or f"圆 (x{cx:+})²+(y{cy:+})²={radius}²"
        .replace("+-", "-").replace("+", "+"),
        dark=dark, dpi=dpi,
    )
    theta = np.linspace(0, 2 * np.pi, 360)
    ax.plot(cx + radius * np.cos(theta), cy + radius * np.sin(theta),
            color=get_apex_color("curve_primary"), linewidth=2.5, zorder=3)

    # 圆心
    ax.scatter([cx], [cy], color=get_apex_color("highlight"),
              s=90, zorder=10, edgecolors="white" if dark else "black",
              linewidth=1.2)
    _annotate_label(ax, (cx, cy), f"({cx:.1f},{cy:.1f})",
                   color=get_apex_color("label"))

    # 半径线
    if show_radius:
        ax.plot([cx, cx + radius], [cy, cy], color="#f39c12",
               linestyle="--", linewidth=1.5, zorder=3)
        _annotate_label(ax, (cx + radius / 2, cy - 0.15), f"r={radius}",
                       color="#f39c12", offset=(0, -12))

    pad = radius * 1.3
    ax.set_xlim(cx - pad, cx + pad)
    ax.set_ylim(cy - pad, cy + pad)
    fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(),
                     {"center": center, "radius": radius})


def plot_ellipse(
    a: float,
    b: float,
    center: tuple[float, float] = (0.0, 0.0),
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业椭圆，标注焦点、半轴、离心率。

    Args:
        a: 长半轴（x 方向）。
        b: 短半轴（y 方向）。
        center: 中心。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if a <= 0 or b <= 0:
        raise PlotError("半轴长度必须为正数。")
    fig, ax = _new_axes(
        title or f"椭圆 x²/{a}² + y²/{b}² = 1",
        dark=dark, dpi=dpi,
    )
    cx, cy = center
    theta = np.linspace(0, 2 * np.pi, 360)

    # 椭圆
    ax.plot(cx + a * np.cos(theta), cy + b * np.sin(theta),
            color=get_apex_color("curve_primary"), linewidth=2.5, zorder=3)

    # 半轴虚线
    ax.plot([cx, cx + a], [cy, cy], color="#f39c12",
           linestyle="--", linewidth=1.2, alpha=0.6)
    ax.plot([cx, cx], [cy, cy + b], color="#f39c12",
           linestyle="--", linewidth=1.2, alpha=0.6)
    _annotate_label(ax, (cx + a / 2, cy), f"a={a}", color="#f39c12")
    _annotate_label(ax, (cx, cy + b / 2), f"b={b}", color="#f39c12")

    # 焦点
    major, minor = max(a, b), min(a, b)
    c = float(np.sqrt(major**2 - minor**2))
    if a >= b:
        foci = [(cx + c, cy), (cx - c, cy)]
    else:
        foci = [(cx, cy + c), (cx, cy - c)]

    for f in foci:
        ax.scatter([f[0]], [f[1]], color=get_apex_color("highlight"),
                  s=80, zorder=10)
        _annotate_label(ax, (f[0], f[1]), f"F(±{c:.2f})",
                       color=get_apex_color("label"))

    eccentricity = round(c / major, 4)
    ax.text(0.98, 0.02, f"e = {eccentricity}",
            transform=ax.transAxes, fontsize=12,
            color=get_apex_color("text_dim"),
            ha="right", va="bottom",
            bbox=dict(facecolor=get_apex_color("axes_bg"),
                     alpha=0.7, edgecolor="none"))

    pad = major * 1.4
    ax.set_xlim(cx - pad, cx + pad)
    ax.set_ylim(cy - pad, cy + pad)
    fig.tight_layout()

    return PlotResult(
        fig, [], ax.get_title(),
        {"foci": foci, "eccentricity": eccentricity, "a": a, "b": b,
         "center": (cx, cy)},
    )


def plot_parabola(
    p: float,
    *,
    horizontal: bool = False,
    vertex: tuple[float, float] = (0.0, 0.0),
    x_range: tuple[float, float] = (-10, 10),
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业抛物线，标注焦点和准线。

    Args:
        p: 焦准距（可为负：horizontal 时负=开口向左，竖直时负=开口向下）。
        horizontal: True=对称轴为 x 轴（y²=2px），False=对称轴为 y 轴（x²=2py）。
        vertex: 顶点坐标。
        x_range: 参数取值范围。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if p == 0:
        raise PlotError("参数 p 不能为 0。")
    fig, ax = _new_axes(
        title or ("抛物线 y²=2px" if horizontal else "抛物线 x²=2py"),
        dark=dark, dpi=dpi,
    )
    vx, vy = vertex

    t = np.linspace(x_range[0], x_range[1], 600)
    if horizontal:
        y = vy + t
        x = vx + t**2 / (2 * p)
        focus = (vx + p / 2, vy)
        directrix_x = vx - p / 2
        ax.axvline(directrix_x, color=get_apex_color("text_dim"),
                  linestyle="--", linewidth=1.2, alpha=0.6)
        _annotate_label(ax, (directrix_x, vy + max(x_range) * 0.7),
                       f"准线 x={directrix_x:.2f}",
                       color=get_apex_color("text_dim"))
    else:
        x = vx + t
        y = vy + t**2 / (2 * p)
        focus = (vx, vy + p / 2)
        directrix_y = vy - p / 2
        ax.axhline(directrix_y, color=get_apex_color("text_dim"),
                  linestyle="--", linewidth=1.2, alpha=0.6)
        _annotate_label(ax, (vx + max(x_range) * 0.5, directrix_y),
                       f"准线 y={directrix_y:.2f}",
                       color=get_apex_color("text_dim"))

    ax.plot(x, y, color=get_apex_color("curve_primary"),
           linewidth=2.5, zorder=3)

    # 焦点
    ax.scatter([focus[0]], [focus[1]], color=get_apex_color("highlight"),
              s=80, zorder=10)
    _annotate_label(ax, focus, f"焦点({focus[0]:.2f},{focus[1]:.2f})",
                   color=get_apex_color("label"))

    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(),
                     {"focus": focus, "p": p, "vertex": (vx, vy),
                      "orientation": "horizontal" if horizontal else "vertical"})


def plot_line(
    *,
    slope: float | None = None,
    intercept: float = 0.0,
    points: list[tuple[float, float]] | None = None,
    x_range: tuple[float, float] = (-10, 10),
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业直线（斜截式或两点式）。

    Args:
        slope: 斜率 k。
        intercept: 截距 b。
        points: 两点 [(x1,y1),(x2,y2)]。
        x_range: x 范围。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    fig, ax = _new_axes(title or "直线", dark=dark, dpi=dpi)
    xs = np.linspace(x_range[0], x_range[1], 200)

    if points:
        if len(points) < 2:
            raise PlotError("两点式需要 2 个点。")
        (x1, y1), (x2, y2) = points[0], points[1]
        if abs(x1 - x2) < 1e-9:
            ax.axvline(x1, color=get_apex_color("curve_primary"),
                      linewidth=2.5)
        else:
            k = (y2 - y1) / (x2 - x1)
            b = y1 - k * x1
            ax.plot(xs, k * xs + b, color=get_apex_color("curve_primary"),
                   linewidth=2.5, zorder=3, antialiased=True)
            _annotate_label(ax, (x_range[1] * 0.7, k * x_range[1] * 0.7 + b),
                          f"k={k:.2f}, b={b:.2f}",
                          color=get_apex_color("text_dim"))
        ax.scatter([x1, x2], [y1, y2], color=get_apex_color("highlight"),
                  s=90, zorder=10)
        _annotate_label(ax, (x1, y1), f"({x1},{y1})",
                       color=get_apex_color("label"))
        _annotate_label(ax, (x2, y2), f"({x2},{y2})",
                       color=get_apex_color("label"))
    elif slope is not None:
        ax.plot(xs, slope * xs + intercept,
                color=get_apex_color("curve_primary"),
                linewidth=2.5, zorder=3, antialiased=True)
        _annotate_label(ax, (x_range[1] * 0.7, slope * x_range[1] * 0.7 + intercept),
                      f"y={slope}x+{intercept}",
                      color=get_apex_color("text_dim"))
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
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业平面向量（带箭头+标注）。

    Args:
        vectors: 向量列表 [(x,y), ...]。
        origin: 公共起点。
        labels: 各向量标签。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if not vectors:
        raise PlotError("至少提供一个向量。")
    fig, ax = _new_axes(title or "平面向量", dark=dark, dpi=dpi)

    palette = ["#e74c3c", "#2ecc71", "#3b8dd8", "#f39c12", "#9b59b6", "#1abc9c"]
    for i, (vx, vy) in enumerate(vectors):
        color = palette[i % len(palette)]
        ax.quiver(
            origin[0], origin[1], vx, vy, angles="xy", scale_units="xy", scale=1,
            color=color, width=0.01, zorder=5,
        )
        lbl = labels[i] if labels and i < len(labels) else f"v{i+1}"
        magnitude = float(np.sqrt(vx**2 + vy**2))
        ax.annotate(
            f"{lbl}\n|{lbl}|={magnitude:.2f}",
            (origin[0] + vx, origin[1] + vy),
            textcoords="offset points", xytext=(8, 8),
            fontsize=12, color=color, fontweight="bold",
            bbox=dict(facecolor=get_apex_color("axes_bg"),
                     alpha=0.75, edgecolor="none", pad=1.5),
        )

    all_x = [origin[0]] + [origin[0] + v[0] for v in vectors]
    all_y = [origin[1]] + [origin[1] + v[1] for v in vectors]
    pad = max(max(abs(np.max(all_x)), abs(np.min(all_x))),
             max(abs(np.max(all_y)), abs(np.min(all_y)))) * 0.3 + 1
    ax.set_xlim(min(all_x) - pad, max(all_x) + pad)
    ax.set_ylim(min(all_y) - pad, max(all_y) + pad)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {"count": len(vectors)})


def plot_hyperbola(
    a: float,
    b: float,
    center: tuple[float, float] = (0.0, 0.0),
    *,
    orientation: str = "horizontal",
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """绘制专业双曲线，标注焦点、渐近线、实轴。

    Args:
        a: 实半轴长度（沿焦点所在轴）。
        b: 虚半轴长度。
        center: 中心坐标。
        orientation: ``"horizontal"``＝焦点在 x 方向（x²/a²−y²/b²=1），
            ``"vertical"``＝焦点在 y 方向（y²/a²−x²/b²=1）。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
    """
    if a <= 0 or b <= 0:
        raise PlotError("a, b 必须为正数。")
    vertical = orientation == "vertical"
    fig, ax = _new_axes(
        title or (f"双曲线 y²/{a}² − x²/{b}² = 1" if vertical
                  else f"双曲线 x²/{a}² − y²/{b}² = 1"),
        dark=dark, dpi=dpi,
    )
    cx, cy = center

    # 以"沿实轴方向 u、垂直方向 v"参数化两支：u = ±a·cosh(t)，v = b·sinh(t)
    t = np.linspace(-2.4, 2.4, 400)
    for sign in (1.0, -1.0):
        u = sign * a * np.cosh(t)
        v = b * np.sinh(t)
        xs, ys = (cx + v, cy + u) if vertical else (cx + u, cy + v)
        ax.plot(xs, ys, color=get_apex_color("curve_primary"),
                linewidth=2.5, zorder=3)

    # 渐近线（过中心）：horizontal 斜率 ±b/a；vertical 斜率 ±a/b
    slope = (a / b) if vertical else (b / a)
    span = max(a, b) * 4
    x_asym = np.array([cx - span, cx + span])
    for s in (slope, -slope):
        ax.plot(x_asym, cy + s * (x_asym - cx), color=get_apex_color("text_dim"),
                linestyle="--", linewidth=1.0, alpha=0.5, zorder=1)

    # 实轴标注
    if vertical:
        ax.plot([cx, cx], [cy, cy + a], color="#f39c12",
                linestyle="-", linewidth=1.2, alpha=0.6, zorder=2)
        _annotate_label(ax, (cx, cy + a / 2), f"a={a}", color="#f39c12")
    else:
        ax.plot([cx, cx + a], [cy, cy], color="#f39c12",
                linestyle="-", linewidth=1.2, alpha=0.6, zorder=2)
        _annotate_label(ax, (cx + a / 2, cy - 0.3), f"a={a}", color="#f39c12")

    # 焦点
    c = float(np.sqrt(a**2 + b**2))
    foci = [(cx, cy + c), (cx, cy - c)] if vertical else [(cx + c, cy), (cx - c, cy)]
    for f in foci:
        ax.scatter([f[0]], [f[1]], color=get_apex_color("highlight"),
                  s=80, zorder=10, edgecolors="white" if dark else "black",
                  linewidth=1.2)
        _annotate_label(ax, f, f"F(±{c:.2f})", color=get_apex_color("label"))

    half_u = max(a * 3, 8)
    half_v = max(b * 3, 8)
    half_x, half_y = (half_v, half_u) if vertical else (half_u, half_v)
    ax.set_xlim(cx - half_x, cx + half_x)
    ax.set_ylim(cy - half_y, cy + half_y)
    fig.tight_layout()
    return PlotResult(
        fig, [], ax.get_title(),
        {"foci": foci, "a": a, "b": b, "c": c,
         "center": (cx, cy), "orientation": "vertical" if vertical else "horizontal"},
    )
