"""结构化配图规格 → 忠实渲染。
v5.9 恢复：原 .py 源码丢失，从 .pyc 还原 + 测试文件推断。

读取一份 FigureSpec（由 AI 生成的坐标规格），输出 matplotlib Figure。
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .exceptions import PlotError
from .models import PlotResult

_ELEV = 30.0
_AZIM = -45.0


# ── 视角工具 ──────────────────────────────────────────────────

def _cam_dir(elev: float, azim: float) -> tuple[np.ndarray, np.ndarray]:
    """返回相机方向 (forward, up) 向量。"""
    el = np.deg2rad(elev)
    az = np.deg2rad(azim)
    fwd = np.array([
        np.cos(el) * np.cos(az),
        np.cos(el) * np.sin(az),
        np.sin(el),
    ])
    up = np.array([
        -np.sin(el) * np.cos(az),
        -np.sin(el) * np.sin(az),
        np.cos(el),
    ])
    return fwd, up


def _project_basis(elev: float, azim: float) -> tuple[np.ndarray, np.ndarray]:
    """给定视角的屏幕平面正交基（right, up）——把 3D 点投到 2D 评估可读性。"""
    fwd, up = _cam_dir(elev, azim)
    right = np.cross(up, fwd)
    right /= np.linalg.norm(right)
    return right, up


def _project2d(pts: list[np.ndarray], elev: float, azim: float) -> np.ndarray:
    """3D 点投影到屏幕 2D 坐标。"""
    right, up = _project_basis(elev, azim)
    proj = np.array([[np.dot(p, right), np.dot(p, up)] for p in pts])
    return proj


def _pt_seg_dist(pt: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """点到线段的最短距离（2D 欧氏）。"""
    ab = b - a
    t = np.dot(pt - a, ab) / max(np.dot(ab, ab), 1e-12)
    t = max(0.0, min(1.0, t))
    return float(np.linalg.norm(pt - (a + t * ab)))


def _view_score(
    pts: list[np.ndarray],
    elev: float,
    azim: float,
    edges: list[tuple[int, int]] | None = None,
) -> float:
    """视角可读性评分。分数无量纲，仅用于同一规格内比较。

    维度：
    - 投影后最小点间距（防顶点重影）为主；
    - 投影包围盒面积为辅（防立体被"拍扁"成一条线/一个面）；
    - 共享顶点的两条棱投影近共线 → 扣分。
    """
    proj = _project2d(pts, elev, azim)
    n = len(proj)
    if n < 2:
        return 0.0

    # 最小点间距
    dmin = float("inf")
    for i in range(n):
        for j in range(i + 1, n):
            d = np.linalg.norm(proj[i] - proj[j])
            if d < dmin:
                dmin = d
    dmin = max(dmin, 1e-9)

    # 包围盒面积
    dx = np.ptp(proj[:, 0])
    dy = np.ptp(proj[:, 1])
    area = max(dx * dy, 1e-9)

    score = dmin * math.sqrt(area)

    # 共线棱扣分
    if edges:
        for i, (a, b) in enumerate(edges):
            for c, d in edges[i + 1:]:
                if a == c or a == d or b == c or b == d:
                    # 共享顶点
                    shared = a if a == c or a == d else b
                    ab = proj[b] - proj[a]
                    cd = proj[d] - proj[c]
                    len_ab = float(np.linalg.norm(ab))
                    len_cd = float(np.linalg.norm(cd))
                    if len_ab > 1e-9 and len_cd > 1e-9:
                        cos = float(np.dot(ab / len_ab, cd / len_cd))
                        if abs(cos) > 0.95:
                            score *= 0.5

    return score


def _best_view(
    pts: list[np.ndarray],
    edges: list[tuple[int, int]] | None = None,
) -> tuple[float, float]:
    """在候选视角网格里确定性地选可读性最高的 (elev, azim)。

    修复退化：同一规格，不同视角下三棱柱可能被拍扁。
    """
    best = (float(_ELEV), float(_AZIM))
    best_score = _view_score(pts, best[0], best[1], edges)
    for elev in range(0, 91, 15):
        for azim in range(-180, 180, 15):
            s = _view_score(pts, float(elev), float(azim), edges)
            if s > best_score:
                best_score = s
                best = (float(elev), float(azim))
    return best


# ── 规格解析 ───────────────────────────────────────────────────

def _coerce_points(spec: dict[str, Any]) -> tuple[dict[str, np.ndarray], int]:
    """把 points 规格转成 {name: np.array}，并返回维数（2 或 3）。"""
    raw = spec.get("points", {})
    if not raw:
        raise PlotError("spec.points 为空")
    out: dict[str, np.ndarray] = {}
    dim = 0
    for name, coords in raw.items():
        arr = np.array(coords, dtype=float)
        if len(arr) not in (2, 3):
            raise PlotError(f"点 {name} 维数 {len(arr)} 非法（需 2 或 3）")
        if dim == 0:
            dim = len(arr)
        elif len(arr) != dim:
            raise PlotError(f"点 {name} 维数 {len(arr)} 与其它点 {dim} 不一致")
        out[name] = arr
    return out, dim


def _seg(a: np.ndarray, b: np.ndarray, n: int = 2) -> dict[str, np.ndarray]:
    """线段采样点字典（供 matplotlib 画线）。"""
    return {"x": np.linspace(a[0], b[0], n), "y": np.linspace(a[1], b[1], n)}


def _right_angle_corner(
    a: np.ndarray, v: np.ndarray, b: np.ndarray, size: float = 0.15
) -> list[list[float]]:
    """返回直角小方块的三段折线顶点（V 处，∠AVB）。"""
    va = a - v
    vb = b - v
    va /= np.linalg.norm(va)
    vb /= np.linalg.norm(vb)
    return [
        v + va * size,
        v + va * size + vb * size,
        v + vb * size,
    ]


# ── 主入口 ─────────────────────────────────────────────────────

def plot_spec(spec: dict[str, Any]) -> PlotResult:
    """把规格渲染成 Figure 对象。

    规格字段：
    - kind: "solid" | "plane" | None（自动推断）
    - points: {name: [x, y, (z)]}
    - edges: [[name, name], ...]
    - faces: [[name, ...], ...]
    - right_angles: [{"at": name, "a": name, "b": name}, ...]
    - title: str
    """
    pts, dim = _coerce_points(spec)
    kind = spec.get("kind") or ("solid" if dim == 3 else "plane")

    if kind == "solid":
        return _plot_solid(pts, spec, dim)
    elif kind == "plane":
        return _plot_plane(pts, spec)
    else:
        raise PlotError(f"不支持的 kind: {kind}")


def _ray_hits_triangle(origin: np.ndarray, direction: np.ndarray,
                       t0: np.ndarray, t1: np.ndarray, t2: np.ndarray,
                       eps: float = 1e-9) -> bool:
    """Möller–Trumbore：从 origin 沿 direction 的射线是否穿过三角形（t>eps）。"""
    e1 = t1 - t0
    e2 = t2 - t0
    h = np.cross(direction, e2)
    a = float(np.dot(e1, h))
    if abs(a) < eps:
        return False
    f = 1.0 / a
    s = origin - t0
    u = f * float(np.dot(s, h))
    if u < -1e-6 or u > 1.0 + 1e-6:
        return False
    q = np.cross(s, e1)
    v = f * float(np.dot(direction, q))
    if v < -1e-6 or u + v > 1.0 + 1e-6:
        return False
    t = f * float(np.dot(e2, q))
    return t > 1e-6


def _plot_solid(pts: dict[str, np.ndarray], spec: dict[str, Any], dim: int) -> PlotResult:
    """立体几何 → **2D 教材风格线稿**（正交投影）。

    v7.1 重写。旧实现用 matplotlib 3D 轴 + ``pathpatch_2d_to_3d``：
      * 侧面被拍到 z=常数平面（俯视投影悬浮鬼影，位置数学上就是错的）；
      * 全部棱恒实线，被遮棱不虚线（违反教材惯例）；
      * 满屏 x/y/z 轴刻度网格——高考真题立体图从不带坐标系。
    现按确定性最优视角做正交投影，输出纯 2D 线稿：可见棱实线、被遮棱
    虚线（射线-三角形求交的画家算法）、直角标记按 3D 折线投影、顶点标签
    沿投影质心向外推避让棱线。
    """
    import matplotlib.pyplot as plt

    names = [n for n in pts]
    edges_raw = spec.get("edges", [])
    edges = [(e[0], e[1]) for e in edges_raw if e[0] in pts and e[1] in pts]
    faces_raw = [f for f in spec.get("faces", []) if len([n for n in f if n in pts]) >= 3]
    right_angles = spec.get("right_angles", [])
    equal_marks = spec.get("equal_marks", [])
    title = spec.get("title", "")

    edge_idx = [(names.index(a), names.index(b)) for a, b in edges]
    # 规格可以指定视角。视角搜索的评分是"最小点距 × √展开面积"，对高度对称的
    # 形状（典型是正方体）会选中体对角线方向：数学上最"展开"，画出来却是个
    # 正六边形轮廓、底面某个顶点落在正中央，与教材里的正方体画法完全不同。
    # 上游若明确知道自己在画什么形状（见 core/solid_spec.py 的确定性求解器），
    # 直接给标准视角比让评分函数猜更可靠。
    view = spec.get("view") or {}
    if "elev" in view and "azim" in view:
        elev, azim = float(view["elev"]), float(view["azim"])
    else:
        elev, azim = _best_view([pts[n] for n in names], edge_idx)
    right, up = _project_basis(elev, azim)
    fwd, _ = _cam_dir(elev, azim)          # 指向相机方向（正交投影视线的反向）

    def proj(p3: np.ndarray) -> np.ndarray:
        return np.array([float(np.dot(p3, right)), float(np.dot(p3, up))])

    P2 = {n: proj(pts[n]) for n in names}

    # 面片三角剖分（扇形），供遮挡测试
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, frozenset]] = []
    for face in faces_raw:
        fnames = [n for n in face if n in pts]
        v = [pts[n] for n in fnames]
        for k in range(1, len(v) - 1):
            tris.append((v[0], v[k], v[k + 1], frozenset(fnames)))

    def _occluded(point3: np.ndarray, skip: frozenset) -> bool:
        return any(
            _ray_hits_triangle(point3, fwd, t0, t1, t2)
            for t0, t1, t2, fset in tris if fset != skip
        )

    def _edge_hidden(a: str, b: str) -> bool:
        if not tris:
            return False
        pa, pb = pts[a], pts[b]
        samples = (0.5 * pa + 0.5 * pb, 0.75 * pa + 0.25 * pb, 0.25 * pa + 0.75 * pb)
        # 含此棱的面自身不遮挡它；≥2 个采样点被其它面挡住才判隐藏（防轮廓抖动）
        own = [fset for *_, fset in tris if a in fset and b in fset]
        hits = 0
        for s in samples:
            if any(_ray_hits_triangle(s, fwd, t0, t1, t2)
                   for t0, t1, t2, fset in tris if fset not in own):
                hits += 1
        return hits >= 2

    fig, ax = plt.subplots(figsize=(5.4, 5.4), dpi=100)

    # 棱：可见实线 / 被遮虚线（教材惯例）
    for a, b in edges:
        pa, pb = P2[a], P2[b]
        hidden = _edge_hidden(a, b)
        ax.plot([pa[0], pb[0]], [pa[1], pb[1]],
                color="#3a5a80", linewidth=1.7 if not hidden else 1.3,
                linestyle="-" if not hidden else (0, (5, 3)), zorder=3)

    # 直角标记：3D 折线按同一投影画（平行投影下自然呈平行四边形角标）
    all2 = np.array([P2[n] for n in names])
    spread = max(float(np.ptp(all2, axis=0).max()), 1e-9)
    ra_size = 0.06 * spread
    for ra in right_angles:
        at, a, b = ra.get("at"), ra.get("a"), ra.get("b")
        if at in pts and a in pts and b in pts:
            corners3 = _right_angle_corner(pts[a], pts[at], pts[b], size=ra_size)
            c2 = [proj(np.asarray(c, dtype=float)) for c in corners3]
            ax.plot([c[0] for c in c2], [c[1] for c in c2],
                    color="#c0392b", linewidth=1.1, zorder=4)

    # 等长刻度（投影后画短斜杠）
    for group in equal_marks:
        for seg in group:
            if len(seg) == 2 and seg[0] in pts and seg[1] in pts:
                _equal_ticks(ax, P2[seg[0]], P2[seg[1]], count=2)

    # 顶点：小圆点 + 标签沿"质心→顶点"方向外推（防压棱/压面）
    centroid = all2.mean(axis=0)
    for n in names:
        p2 = P2[n]
        ax.scatter([p2[0]], [p2[1]], s=16, color="#2c3e50", zorder=6)
        d = p2 - centroid
        norm = float(np.linalg.norm(d))
        offset = (d / norm if norm > 1e-9 else np.array([0.7, 0.7])) * spread * 0.045
        ax.annotate(n, (p2[0] + offset[0], p2[1] + offset[1]),
                    fontsize=12, fontweight="bold", color="#1a2433",
                    ha="center", va="center", zorder=7)

    ax.set_aspect("equal")
    ax.set_axis_off()                       # 真题立体图不带坐标系
    # 边距要同时容下"标签外推距离"与"标签本身的字宽字高"。此前只留
    # spread*0.12，而标签锚点已经外推了 spread*0.045，最外侧顶点（如底面
    # 最下方那个）的字会被裁到画布外——图上那个点看着没有名字。
    pad = spread * 0.22
    ax.set_xlim(all2[:, 0].min() - pad, all2[:, 0].max() + pad)
    ax.set_ylim(all2[:, 1].min() - pad, all2[:, 1].max() + pad)
    if title:
        ax.set_title(title, fontsize=11, color="#5a6a80")

    fig.tight_layout()
    return PlotResult(fig, meta={"type": "spec_solid", "elev": elev, "azim": azim,
                                 "projection": "orthographic-2d"})


def _plot_plane(pts: dict[str, np.ndarray], spec: dict[str, Any]) -> PlotResult:
    """2D 平面几何渲染（教材线稿风：无坐标轴、标签外推避让）。"""
    import matplotlib.pyplot as plt

    names = list(pts.keys())
    arr = np.array([pts[n][:2] for n in names])
    edges_raw = spec.get("edges", [])
    right_angles = spec.get("right_angles", [])
    equal_marks = spec.get("equal_marks", [])
    title = spec.get("title", "")

    fig, ax = plt.subplots(figsize=(5, 5), dpi=100)
    spread = max(float(np.ptp(arr, axis=0).max()), 1e-9)

    # 边
    for e in edges_raw:
        if e[0] in pts and e[1] in pts:
            a, b = pts[e[0]], pts[e[1]]
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#3a5a80", linewidth=1.7, zorder=3)

    # 直角标记
    for ra in right_angles:
        at, a, b = ra.get("at"), ra.get("a"), ra.get("b")
        if at in pts and a in pts and b in pts:
            corners = _right_angle_corner(pts[a][:2], pts[at][:2], pts[b][:2],
                                          size=0.06 * spread)
            xs = [c[0] for c in corners]
            ys = [c[1] for c in corners]
            ax.plot(xs, ys, color="#c0392b", linewidth=1.1, zorder=4)

    # 等长标记
    for group in equal_marks:
        for seg in group:
            if seg[0] in pts and seg[1] in pts:
                a, b = pts[seg[0]], pts[seg[1]]
                _equal_ticks(ax, a[:2], b[:2], count=2)

    # 顶点：小圆点 + 标签沿质心方向外推（不压边）
    centroid = arr.mean(axis=0)
    for name in names:
        p = pts[name][:2]
        ax.scatter([p[0]], [p[1]], s=16, color="#2c3e50", zorder=6)
        d = p - centroid
        norm = float(np.linalg.norm(d))
        offset = (d / norm if norm > 1e-9 else np.array([0.7, 0.7])) * spread * 0.05
        ax.annotate(name, (p[0] + offset[0], p[1] + offset[1]),
                    fontsize=12, fontweight="bold", color="#1a2433",
                    ha="center", va="center", zorder=7)

    ax.set_aspect("equal")
    ax.set_axis_off()                      # 真题平面几何图不带坐标系
    pad = spread * 0.12
    ax.set_xlim(arr[:, 0].min() - pad, arr[:, 0].max() + pad)
    ax.set_ylim(arr[:, 1].min() - pad, arr[:, 1].max() + pad)
    if title:
        ax.set_title(title, fontsize=11, color="#5a6a80")

    fig.tight_layout()
    return PlotResult(fig, meta={"type": "spec_plane"})


def _equal_ticks(ax, p: np.ndarray, q: np.ndarray, count: int = 2) -> None:
    """在线段 pq 中点画 count 道垂直短刻度（表示等长）。"""
    mid = (p + q) / 2
    direction = q - p
    length = float(np.linalg.norm(direction))
    if length < 1e-9:
        return
    direction /= length
    normal = np.array([-direction[1], direction[0]])
    tick_size = min(length * 0.08, 0.15)
    for i in range(count):
        offset = (i - (count - 1) / 2) * tick_size * 1.5
        center = mid + normal * offset
        start = center - direction * tick_size
        end = center + direction * tick_size
        ax.plot([start[0], end[0]], [start[1], end[1]], color="gray", linewidth=1)


def _spread(ax) -> None:
    """已弃用——保留签名以兼容旧代码。"""
    pass


def _equal_aspect_3d(ax) -> None:
    """已弃用——保留签名以兼容旧代码。"""
    pass