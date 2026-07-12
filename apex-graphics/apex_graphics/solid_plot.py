"""立体几何图形 — 专业 3D 渲染。

长方体、棱锥、圆柱、球及其变体。
特性：深色主题、优化视角、三轴等比例、颜色映射。
"""

from __future__ import annotations

import numpy as np

from ._backend import apex_style, get_apex_color, plt
from .exceptions import PlotError
from .models import PlotResult

from mpl_toolkits.mplot3d import Axes3D  # noqa: F401


def _new_3d(title: str, *, dark: bool = True, dpi: int = 150):
    """创建 3D 坐标区（专业样式）。"""
    with apex_style(dark=dark, dpi=dpi):
        fig = plt.figure(figsize=(7, 7))
        ax = fig.add_subplot(111, projection="3d")
        ax.set_facecolor(get_apex_color("axes_bg"))

        # 轴 pane 样式
        for axis in [ax.xaxis, ax.yaxis, ax.zaxis]:
            axis.pane.fill = True
            axis.pane.set_facecolor(get_apex_color("axes_bg"))
            axis.pane.set_alpha(0.3)
            axis.pane.set_edgecolor(get_apex_color("grid"))
            axis.line.set_color(get_apex_color("axis"))

        ax.set_title(title, color=get_apex_color("text"),
                    fontsize=14, fontweight="bold", pad=20)
        ax.set_xlabel("x", color=get_apex_color("text_dim"), fontsize=11, labelpad=8)
        ax.set_ylabel("y", color=get_apex_color("text_dim"), fontsize=11, labelpad=8)
        ax.set_zlabel("z", color=get_apex_color("text_dim"), fontsize=11, labelpad=8)
        ax.tick_params(colors=get_apex_color("text_dim"), labelsize=9)
    return fig, ax


def plot_cuboid(
    length: float = 1.0,
    width: float = 1.0,
    height: float = 1.0,
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 150,
    face_alpha: float = 0.25,
) -> PlotResult:
    """绘制专业长方体。

    Args:
        length, width, height: 长宽高。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
        face_alpha: 面透明度。
    """
    if min(length, width, height) <= 0:
        raise PlotError("长宽高必须为正数。")
    fig, ax = _new_3d(title or f"长方体 {length}×{width}×{height}",
                      dark=dark, dpi=dpi)

    verts = np.array([
        [0, 0, 0], [length, 0, 0], [length, width, 0], [0, width, 0],
        [0, 0, height], [length, 0, height], [length, width, height], [0, width, height],
    ])

    # 定义 6 个面（顶点索引）
    faces = [
        ([0, 1, 2, 3], "底面"),
        ([4, 5, 6, 7], "顶面"),
        ([0, 1, 5, 4], "前面"),
        ([2, 3, 7, 6], "后面"),
        ([0, 3, 7, 4], "左面"),
        ([1, 2, 6, 5], "右面"),
    ]

    colors = [
        "#3b8dd8", "#457B9D", "#2a9d8f",
        "#6a4c93", "#e74c3c", "#f39c12",
    ]

    for (indices, name), color in zip(faces, colors):
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        face_verts = [verts[i] for i in indices]
        poly = Poly3DCollection([face_verts], alpha=face_alpha,
                                facecolor=color, edgecolor=get_apex_color("axis"),
                                linewidth=0.8)
        ax.add_collection3d(poly)

    # 顶点标注
    ax.scatter(verts[:, 0], verts[:, 1], verts[:, 2],
              color=get_apex_color("highlight"), s=25, zorder=10)

    _set_equal_3d(ax, verts)
    ax.view_init(elev=20, azim=-45)
    fig.tight_layout()

    volume = length * width * height
    surface = 2 * (length * width + width * height + length * height)
    return PlotResult(fig, [], ax.get_title(),
                     {"volume": volume, "surface_area": surface})


def plot_tetrahedron(
    vertices: list[tuple[float, float, float]],
    *,
    edges: list[tuple[int, int]] | None = None,
    labels: list[str] | None = None,
    highlight_edges: list[tuple[int, int]] | None = None,
    highlight_faces: list[list[int]] | None = None,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 150,
) -> PlotResult:
    """绘制通用三棱锥/四面体（自定义顶点坐标）。

    适用于立体几何题目配图：给定四个顶点坐标，自动计算可见性，
    绘制带透明面的 3D 四面体，标注顶点字母，区分实线/虚线边。

    Args:
        vertices: 四个顶点坐标 [(x1,y1,z1), (x2,y2,z2), ...]。
        edges: 要绘制的边（顶点索引对）。默认绘制全部 6 条边。
        labels: 顶点标签（如 ["P", "A", "B", "C"]）。默认 ["V0", "V1", "V2", "V3"]。
        highlight_edges: 高亮边（如垂线、中线），用不同颜色标注。
        highlight_faces: 高亮面（顶点索引列表），用于标注底面/侧面。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。

    Returns:
        :class:`PlotResult` 包含四面体元数据。

    Example::

        # 三棱锥 P-ABC，PA⊥底面ABC，AB=AC=2，∠BAC=90°
        result = plot_tetrahedron(
            vertices=[(0, 0, 2), (0, 0, 0), (2, 0, 0), (0, 2, 0)],
            labels=["P", "A", "B", "C"],
            title="三棱锥 P−ABC",
        )
    """
    if len(vertices) != 4:
        raise PlotError("四面体需要恰好 4 个顶点。")

    fig, ax = _new_3d(
        title or "三棱锥",
        dark=dark, dpi=dpi,
    )

    pts = np.array(vertices, dtype=float)
    label_labels = labels or [f"V{i}" for i in range(4)]

    # 默认 6 条边
    _all_edges = [
        (0, 1), (0, 2), (0, 3),  # 从顶点 0 出发
        (1, 2), (1, 3),          # 底面边
        (2, 3),
    ]
    edge_list = edges if edges is not None else _all_edges

    # 高亮边集合（用于判断虚线/实线）
    hl_edge_set = set()
    if highlight_edges:
        for e in highlight_edges:
            hl_edge_set.add(tuple(sorted(e)))

    # 面定义（4 个三角形面，每个面 3 个顶点索引）
    _faces = [
        [0, 1, 2],  # 面 0-1-2
        [0, 1, 3],  # 面 0-1-3
        [0, 2, 3],  # 面 0-2-3
        [1, 2, 3],  # 底面 1-2-3
    ]
    face_colors = ["#e74c3c", "#2ecc71", "#3b8dd8", "#f39c12"]
    face_names = ["面 PAB", "面 PAC", "面 PBC", "底面 ABC"]

    # 确定观察视角：取 elev=20, azim=-45 作为默认
    # 计算面的可见性（基于法向量与相机方向的点积）
    elev_rad = np.radians(20)
    azim_rad = np.radians(-45)
    cam_dir = np.array([
        np.cos(elev_rad) * np.sin(azim_rad),
        np.cos(elev_rad) * np.cos(azim_rad),
        np.sin(elev_rad),
    ])

    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    # 绘制面（半透明）
    for i, face_indices in enumerate(_faces):
        if highlight_faces and i in highlight_faces:
            alpha = 0.35
        else:
            alpha = 0.15
        face_verts = [pts[j] for j in face_indices]
        poly = Poly3DCollection([face_verts], alpha=alpha,
                                facecolor=face_colors[i],
                                edgecolor="none")
        ax.add_collection3d(poly)

    # 绘制边：根据可见性决定实线/虚线
    # 一条边如果其两个相邻面都背向相机，则为虚线（被遮挡）
    for ei, (a, b) in enumerate(edge_list):
        # 找到包含此边的两个面
        adjacent_faces = []
        for fi, face in enumerate(_faces):
            if a in face and b in face:
                adjacent_faces.append(fi)

        # 计算边的可见性
        is_hidden = False
        if len(adjacent_faces) == 2:
            # 检查两个面的法向量
            face_normals = []
            for fi in adjacent_faces:
                v0 = pts[_faces[fi][0]]
                v1 = pts[_faces[fi][1]]
                v2 = pts[_faces[fi][2]]
                normal = np.cross(v1 - v0, v2 - v0)
                if np.linalg.norm(normal) > 1e-10:
                    normal = normal / np.linalg.norm(normal)
                    face_normals.append(normal)

            # 如果两个法向量都背向相机，边被遮挡
            if all(fn.dot(cam_dir) < 0 for fn in face_normals):
                is_hidden = True

        # 判断是否为高亮边
        edge_key = tuple(sorted((a, b)))
        is_highlighted = edge_key in hl_edge_set

        if is_highlighted:
            color = "#ffffff"
            lw = 2.5
        elif is_hidden:
            color = get_apex_color("grid")
            lw = 1.2
        else:
            color = get_apex_color("axis")
            lw = 1.8

        ax.plot(
            [pts[a][0], pts[b][0]],
            [pts[a][1], pts[b][1]],
            [pts[a][2], pts[b][2]],
            color=color, linewidth=lw,
            linestyle="--" if is_hidden else "-",
            zorder=5,
        )

    # 顶点标注
    for i, (vx, vy, vz) in enumerate(pts):
        zorder = 10
        if i == 0:
            # 第一个顶点（通常是棱锥顶点）高亮
            ax.scatter([vx], [vy], [vz],
                      color=get_apex_color("highlight"), s=40, zorder=zorder)
        else:
            ax.scatter([vx], [vy], [vz],
                      color=get_apex_color("curve_primary"), s=30, zorder=zorder)

        # 标签偏移（沿相机方向偏移，避免遮挡）
        offset = cam_dir * 0.3
        ax.text(vx + offset[0], vy + offset[1], vz + offset[2],
                label_labels[i],
                color=get_apex_color("label"), fontsize=12,
                fontweight="bold", zorder=11)

    # 标注高亮面（如果有）
    if highlight_faces:
        for fi in highlight_faces:
            if fi < len(_faces):
                face_pts = pts[_faces[fi]]
                centroid = face_pts.mean(axis=0)
                # 沿法向量方向放置标签
                v0, v1, v2 = face_pts
                normal = np.cross(v1 - v0, v2 - v0)
                if np.linalg.norm(normal) > 1e-10:
                    normal = normal / np.linalg.norm(normal) * 0.5
                    centroid += normal
                ax.text(centroid[0], centroid[1], centroid[2],
                        face_names[fi],
                        color=face_colors[fi], fontsize=9,
                        fontweight="bold", zorder=10,
                        bbox=dict(facecolor=get_apex_color("axes_bg"),
                                  alpha=0.8, edgecolor="none"))

    _set_equal_3d(ax, pts)
    ax.view_init(elev=20, azim=-45)
    fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(), {
        "vertices": [list(v) for v in pts],
        "labels": label_labels,
        "edges": [list(e) for e in edge_list],
        "type": "tetrahedron",
    })


def plot_pyramid(
    base: float = 2.0,
    height: float = 2.0,
    *,
    sides: int = 4,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 150,
    face_alpha: float = 0.3,
) -> PlotResult:
    """绘制专业正棱锥。

    Args:
        base: 底边长。
        height: 棱锥高。
        sides: 底面边数。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
        face_alpha: 面透明度。
    """
    if base <= 0 or height <= 0 or sides < 3:
        raise PlotError("底边/高需为正，且棱数 ≥ 3。")
    fig, ax = _new_3d(title or f"{sides}棱锥", dark=dark, dpi=dpi)

    angles = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    r = base / 2
    base_pts = np.array([[r * np.cos(a), r * np.sin(a), 0] for a in angles])
    apex = np.array([0, 0, height])

    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    # 底面
    base_poly = Poly3DCollection([base_pts], alpha=face_alpha,
                                 facecolor="#3b8dd8", edgecolor=get_apex_color("axis"),
                                 linewidth=0.8)
    ax.add_collection3d(base_poly)

    # 侧面
    side_colors = ["#e74c3c", "#2ecc71", "#f39c12", "#9b59b6",
                   "#1abc9c", "#e67e22"]
    for i in range(sides):
        nxt = (i + 1) % sides
        tri = [base_pts[i], base_pts[nxt], apex]
        poly = Poly3DCollection([tri], alpha=face_alpha,
                                facecolor=side_colors[i % len(side_colors)],
                                edgecolor=get_apex_color("axis"),
                                linewidth=0.8)
        ax.add_collection3d(poly)

    ax.scatter(*apex, color=get_apex_color("highlight"), s=40, zorder=10)
    _set_equal_3d(ax, np.vstack([base_pts, apex]))
    ax.view_init(elev=25, azim=-40)
    fig.tight_layout()

    return PlotResult(fig, [], ax.get_title(),
                     {"sides": sides, "height": height})


def plot_cylinder(
    radius: float = 1.0,
    height: float = 2.0,
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 150,
    resolution: int = 80,
) -> PlotResult:
    """绘制专业圆柱。

    Args:
        radius: 底面半径。
        height: 圆柱高。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
        resolution: 圆周分辨率。
    """
    if radius <= 0 or height <= 0:
        raise PlotError("半径与高必须为正数。")
    fig, ax = _new_3d(title or "圆柱", dark=dark, dpi=dpi)

    theta = np.linspace(0, 2 * np.pi, resolution)
    z_vals = np.linspace(0, height, 20)
    theta_grid, z_grid = np.meshgrid(theta, z_vals)
    x_surf = radius * np.cos(theta_grid)
    y_surf = radius * np.sin(theta_grid)

    # 侧面
    ax.plot_surface(x_surf, y_surf, z_grid, color="#3b8dd8",
                   alpha=0.45, linewidth=0, antialiased=True)

    # 顶/底圆
    for zz in (0, height):
        x_c = radius * np.cos(theta)
        y_c = radius * np.sin(theta)
        # 填充圆
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        circle_verts = list(zip(x_c, y_c, [zz] * len(theta)))
        poly = Poly3DCollection([circle_verts], alpha=0.35,
                                facecolor="#457B9D",
                                edgecolor=get_apex_color("axis"),
                                linewidth=0.6)
        ax.add_collection3d(poly)

    _set_equal_3d(ax, np.array([
        [-radius, -radius, 0], [radius, radius, height],
    ]))
    ax.view_init(elev=20, azim=-50)
    fig.tight_layout()

    volume = float(np.pi * radius**2 * height)
    return PlotResult(fig, [], ax.get_title(),
                     {"volume": round(volume, 4)})


def plot_sphere(
    radius: float = 1.0,
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 150,
    resolution: int = 60,
) -> PlotResult:
    """绘制专业球体。

    Args:
        radius: 半径。
        title: 标题。
        dark: 深色主题。
        dpi: 输出 DPI。
        resolution: 分辨率。
    """
    if radius <= 0:
        raise PlotError("半径必须为正数。")
    fig, ax = _new_3d(title or "球", dark=dark, dpi=dpi)

    u = np.linspace(0, 2 * np.pi, resolution)
    v = np.linspace(0, np.pi, resolution // 2)
    x = radius * np.outer(np.cos(u), np.sin(v))
    y = radius * np.outer(np.sin(u), np.sin(v))
    z = radius * np.outer(np.ones_like(u), np.cos(v))

    ax.plot_surface(x, y, z, color="#3b8dd8", alpha=0.45,
                   linewidth=0, antialiased=True, shade=True)

    # 赤道与经线
    for angle in [0, np.pi/2, np.pi, 3*np.pi/2]:
        line_x = np.array([radius * np.cos(angle) * np.sin(vi) for vi in v])
        line_y = np.array([radius * np.sin(angle) * np.sin(vi) for vi in v])
        line_z = np.array([radius * np.cos(vi) for vi in v])
        ax.plot(line_x, line_y, line_z,
               color=get_apex_color("grid"), linewidth=0.5, alpha=0.4)

    _set_equal_3d(ax, np.array([[-radius]*3, [radius]*3]))
    ax.view_init(elev=20, azim=-45)
    fig.tight_layout()

    volume = float(4 / 3 * np.pi * radius**3)
    return PlotResult(fig, [], ax.get_title(),
                     {"volume": round(volume, 4)})


def _set_equal_3d(ax, points: np.ndarray) -> None:
    """让三轴比例一致，避免立体图变形。"""
    max_range = (points.max(axis=0) - points.min(axis=0)).max() / 2
    mid = points.mean(axis=0)
    if max_range <= 0:
        max_range = 1
    ax.set_xlim(mid[0] - max_range, mid[0] + max_range)
    ax.set_ylim(mid[1] - max_range, mid[1] + max_range)
    ax.set_zlim(max(0, mid[2] - max_range), mid[2] + max_range)
