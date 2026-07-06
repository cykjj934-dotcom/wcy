"""立体几何图形（基础）：长方体、棱锥、圆柱、圆锥、球。

使用 matplotlib mplot3d，可旋转视角（交互式环境下）。"""

from __future__ import annotations

import numpy as np

from ._backend import plt
from .exceptions import PlotError
from .models import PlotResult

# 导入 3D 投影。
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401


def _new_3d(title: str):
    fig = plt.figure(figsize=(6, 6))
    ax = fig.add_subplot(111, projection="3d")
    ax.set_title(title)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_zlabel("z")
    return fig, ax


def plot_cuboid(
    length: float = 1.0, width: float = 1.0, height: float = 1.0, *, title: str | None = None
) -> PlotResult:
    """绘制长方体（length=width=height 时为正方体）。

    Examples:
        >>> r = plot_cuboid(2, 1, 1)
        >>> r.close()
    """
    if min(length, width, height) <= 0:
        raise PlotError("长宽高必须为正数。")
    fig, ax = _new_3d(title or f"长方体 {length}×{width}×{height}")
    # 8 个顶点。
    verts = np.array([
        [0, 0, 0], [length, 0, 0], [length, width, 0], [0, width, 0],
        [0, 0, height], [length, 0, height], [length, width, height], [0, width, height],
    ])
    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),  # 底面
        (4, 5), (5, 6), (6, 7), (7, 4),  # 顶面
        (0, 4), (1, 5), (2, 6), (3, 7),  # 侧棱
    ]
    for a, b in edges:
        ax.plot(*zip(verts[a], verts[b]), color="#1D3557", linewidth=1.5)
    ax.scatter(verts[:, 0], verts[:, 1], verts[:, 2], color="#E63946", s=20)
    _set_equal_3d(ax, verts)
    fig.tight_layout()
    volume = length * width * height
    surface = 2 * (length * width + width * height + length * height)
    return PlotResult(fig, [], ax.get_title(), {"volume": volume, "surface_area": surface})


def plot_pyramid(
    base: float = 2.0, height: float = 2.0, *, sides: int = 4, title: str | None = None
) -> PlotResult:
    """绘制正棱锥（默认四棱锥）。"""
    if base <= 0 or height <= 0 or sides < 3:
        raise PlotError("底边/高需为正，且棱数 ≥ 3。")
    fig, ax = _new_3d(title or f"{sides}棱锥")
    angles = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    r = base / 2
    base_pts = np.array([[r * np.cos(a), r * np.sin(a), 0] for a in angles])
    apex = np.array([0, 0, height])
    # 底面边。
    for i in range(sides):
        nxt = (i + 1) % sides
        ax.plot(*zip(base_pts[i], base_pts[nxt]), color="#1D3557", linewidth=1.5)
        ax.plot(*zip(base_pts[i], apex), color="#2A9D8F", linewidth=1.2)
    ax.scatter(*apex, color="#E63946", s=30)
    _set_equal_3d(ax, np.vstack([base_pts, apex]))
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(), {"sides": sides, "height": height})


def plot_cylinder(
    radius: float = 1.0, height: float = 2.0, *, title: str | None = None
) -> PlotResult:
    """绘制圆柱。"""
    if radius <= 0 or height <= 0:
        raise PlotError("半径与高必须为正数。")
    fig, ax = _new_3d(title or "圆柱")
    theta = np.linspace(0, 2 * np.pi, 60)
    z = np.linspace(0, height, 2)
    theta_grid, z_grid = np.meshgrid(theta, z)
    x = radius * np.cos(theta_grid)
    y = radius * np.sin(theta_grid)
    ax.plot_surface(x, y, z_grid, color="#457B9D", alpha=0.5)
    for zz in (0, height):
        ax.plot(radius * np.cos(theta), radius * np.sin(theta), zz, color="#1D3557")
    fig.tight_layout()
    volume = float(np.pi * radius**2 * height)
    return PlotResult(fig, [], ax.get_title(), {"volume": round(volume, 4)})


def plot_sphere(radius: float = 1.0, *, title: str | None = None) -> PlotResult:
    """绘制球。"""
    if radius <= 0:
        raise PlotError("半径必须为正数。")
    fig, ax = _new_3d(title or "球")
    u = np.linspace(0, 2 * np.pi, 40)
    v = np.linspace(0, np.pi, 20)
    x = radius * np.outer(np.cos(u), np.sin(v))
    y = radius * np.outer(np.sin(u), np.sin(v))
    z = radius * np.outer(np.ones_like(u), np.cos(v))
    ax.plot_surface(x, y, z, color="#457B9D", alpha=0.5)
    fig.tight_layout()
    volume = float(4 / 3 * np.pi * radius**3)
    return PlotResult(fig, [], ax.get_title(), {"volume": round(volume, 4)})


def _set_equal_3d(ax, points: np.ndarray) -> None:
    """让三轴比例一致，避免立体图变形。"""
    max_range = (points.max(axis=0) - points.min(axis=0)).max() / 2
    mid = points.mean(axis=0)
    if max_range <= 0:
        max_range = 1
    ax.set_xlim(mid[0] - max_range, mid[0] + max_range)
    ax.set_ylim(mid[1] - max_range, mid[1] + max_range)
    ax.set_zlim(max(0, mid[2] - max_range), mid[2] + max_range)
