"""spec_plot：结构化配图规格 → 忠实渲染。"""

from __future__ import annotations

import pytest

from apex_graphics.exceptions import PlotError
from apex_graphics.renderer import to_png
from apex_graphics.spec_plot import plot_spec


def test_solid_spec_renders() -> None:
    # 三棱锥 P-ABC，PA⊥底面，D 为 BC 中点
    spec = {
        "kind": "solid",
        "points": {"A": [0, 0, 0], "B": [2, 0, 0], "C": [1, 1.732, 0],
                   "P": [0, 0, 2], "D": [1.5, 0.866, 0]},
        "edges": [["P", "A"], ["P", "B"], ["P", "C"], ["A", "B"],
                  ["A", "C"], ["B", "C"], ["P", "D"], ["A", "D"]],
        "faces": [["A", "B", "C"], ["P", "A", "B"], ["P", "A", "C"], ["P", "B", "C"]],
        "right_angles": [{"at": "A", "a": "P", "b": "B"}],
        "title": "三棱锥 P-ABC",
    }
    r = plot_spec(spec)
    assert to_png(r)[:4] == b"\x89PNG"
    assert r.meta["type"] == "spec_solid"
    r.close()


def test_plane_spec_renders() -> None:
    spec = {
        "kind": "plane",
        "points": {"A": [0, 0], "B": [4, 0], "C": [0, 3]},
        "edges": [["A", "B"], ["B", "C"], ["C", "A"]],
        "right_angles": [{"at": "A", "a": "B", "b": "C"}],
        "equal_marks": [[["A", "B"], ["A", "C"]]],
        "title": "Rt△ABC",
    }
    r = plot_spec(spec)
    assert to_png(r)[:4] == b"\x89PNG"
    assert r.meta["type"] == "spec_plane"
    r.close()


def test_plane_dim_inferred_from_points() -> None:
    # 未给 kind，二维点应判为 plane
    r = plot_spec({"points": {"A": [0, 0], "B": [1, 0], "C": [0, 1]},
                   "edges": [["A", "B"], ["B", "C"]]})
    assert r.meta["type"] == "spec_plane"
    r.close()


def test_bad_points_raise() -> None:
    with pytest.raises(PlotError):
        plot_spec({"points": {}})
    with pytest.raises(PlotError):
        plot_spec({"points": {"A": [0, 0, 0, 0]}})  # 4 维非法


def test_best_view_avoids_degenerate_projection():
    """视角搜索：正三棱柱在任何坐标系摆放下，选出的视角都不得让顶点投影重叠/拍扁。"""
    import numpy as np
    from apex_graphics.spec_plot import _best_view, _view_score, _ELEV, _AZIM

    # 一个容易在默认视角退化的三棱柱（底面斜放，两点在 -45° 方位角下近乎共线）
    pts = [np.array(p, dtype=float) for p in [
        [0, 0, 0], [2, 2, 0], [2.2, -0.1, 0],
        [0, 0, 2], [2, 2, 2], [2.2, -0.1, 2],
    ]]
    elev, azim = _best_view(pts)
    assert _view_score(pts, elev, azim) >= _view_score(pts, _ELEV, _AZIM) - 1e-9
    # 选出的视角下，最小投影点间距不低于展布的 8%（经验下限，防重影）
    from apex_graphics.spec_plot import _project2d
    proj = _project2d(pts, elev, azim)
    spread = max(float(np.ptp(proj, axis=0).max()), 1e-9)
    dmin = min(
        float(np.linalg.norm(proj[i] - proj[j]))
        for i in range(len(proj)) for j in range(i + 1, len(proj))
    )
    assert dmin / spread > 0.08, f"视角 elev={elev} azim={azim} 仍有重影 dmin/spread={dmin/spread:.3f}"


def test_view_score_penalizes_collinear_edges():
    """8c 回归：共享顶点的两条棱投影共线的视角要被扣分。"""
    import numpy as np
    from apex_graphics.spec_plot import _view_score

    # 人为制造退化：把两条棱压到同一投影方向（elev=0 沿 y 轴看 x-z 平面构型）
    flat = [np.array([0.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0]),
            np.array([2.0, 0.0, 0.0]), np.array([1.0, 0.0, 1.0])]
    flat_edges = [(0, 1), (1, 2), (0, 3)]
    degenerate = _view_score(flat, 0.0, 0.0, flat_edges)
    healthy = _view_score(flat, 30.0, -60.0, flat_edges)
    assert healthy > degenerate


def test_solid_negative_z_not_clipped():
    """bug 1e 回归（v7.1 口径）：含负 z 顶点在 2D 投影视野内，不得被裁掉。

    渲染已从 matplotlib 3D 轴改为教材风格 2D 正交投影线稿——语义不变：
    所有顶点的投影必须落在画布视野里。
    """
    import numpy as np
    from apex_graphics.spec_plot import plot_spec, _project_basis

    r = plot_spec({
        "kind": "solid",
        "points": {"A": [0, 0, -2], "B": [2, 0, 0], "C": [0, 2, 0], "D": [0, 0, 2]},
        "edges": [["A", "B"], ["A", "C"], ["A", "D"], ["B", "C"], ["B", "D"], ["C", "D"]],
    })
    ax = r.figure.axes[0]
    assert r.meta.get("projection") == "orthographic-2d"
    right, up = _project_basis(float(r.meta["elev"]), float(r.meta["azim"]))
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    for p in ([0, 0, -2], [2, 0, 0], [0, 2, 0], [0, 0, 2]):
        v = np.asarray(p, dtype=float)
        px, py = float(v @ right), float(v @ up)
        assert x0 <= px <= x1 and y0 <= py <= y1, f"顶点 {p} 投影出界"
    r.close()


def test_solid_hidden_edges_dashed():
    """教材惯例回归：带面片的三棱锥必须画出至少一条被遮虚线棱。"""
    from apex_graphics.spec_plot import plot_spec

    r = plot_spec({
        "kind": "solid",
        "points": {"A": [0, 0, 0], "B": [4, 0, 0], "C": [2, 3, 0], "P": [1, 1, 4]},
        "edges": [["A", "B"], ["B", "C"], ["C", "A"],
                  ["P", "A"], ["P", "B"], ["P", "C"]],
        "faces": [["A", "B", "C"], ["P", "A", "B"], ["P", "B", "C"], ["P", "C", "A"]],
    })
    ax = r.figure.axes[0]
    styles = {str(ln.get_linestyle()) for ln in ax.lines}
    assert any(s not in ("-", "solid") for s in styles), f"无虚线棱: {styles}"
    r.close()
