"""统计图表与立体几何测试。"""

from __future__ import annotations

import pytest

from apex_graphics import (
    PlotError,
    bar_chart,
    box_plot,
    heatmap,
    histogram,
    line_chart,
    pie_chart,
    plot_cuboid,
    plot_cylinder,
    plot_pyramid,
    plot_sphere,
    plot_tetrahedron,
    scatter_plot,
    to_png,
)


def _ok(result) -> bool:
    return to_png(result)[:4] == b"\x89PNG"


# ---- 统计图 ----


def test_bar_chart() -> None:
    assert _ok(bar_chart(["概念错", "计算错", "审题错"], [5, 8, 3], title="错题分布"))


def test_bar_chart_horizontal() -> None:
    assert _ok(bar_chart(["a", "b"], [1, 2], horizontal=True))


def test_bar_chart_mismatch() -> None:
    with pytest.raises(PlotError):
        bar_chart(["a"], [1, 2])


def test_line_chart() -> None:
    assert _ok(line_chart([1, 2, 3, 4], [0.6, 0.7, 0.75, 0.82], title="正确率趋势"))


def test_pie_chart() -> None:
    assert _ok(pie_chart(["函数", "导数", "数列"], [40, 35, 25]))


def test_pie_donut() -> None:
    assert _ok(pie_chart(["a", "b"], [1, 1], donut=True))


def test_pie_invalid() -> None:
    with pytest.raises(PlotError):
        pie_chart(["a", "b"], [0, 0])


def test_scatter() -> None:
    assert _ok(scatter_plot([1, 2, 3], [2, 4, 6]))


def test_histogram() -> None:
    assert _ok(histogram([1, 2, 2, 3, 3, 3, 4, 4, 5], bins=5))


def test_histogram_empty() -> None:
    with pytest.raises(PlotError):
        histogram([])


def test_box_plot() -> None:
    assert _ok(box_plot([[1, 2, 3, 4], [2, 3, 4, 5, 6]], labels=["组1", "组2"]))


def test_heatmap() -> None:
    matrix = [[0.8, 0.6, 0.9], [0.5, 0.7, 0.4]]
    assert _ok(heatmap(matrix, row_labels=["函数", "导数"], col_labels=["易", "中", "难"]))


def test_heatmap_invalid() -> None:
    with pytest.raises(PlotError):
        heatmap([])


# ---- 立体几何 ----


def test_cuboid_volume_surface() -> None:
    r = plot_cuboid(2, 3, 4)
    assert r.meta["volume"] == 24
    assert r.meta["surface_area"] == 2 * (6 + 12 + 8)
    assert _ok(r)


def test_cube() -> None:
    assert _ok(plot_cuboid(2, 2, 2))


def test_cuboid_bad() -> None:
    with pytest.raises(PlotError):
        plot_cuboid(0, 1, 1)


def test_pyramid() -> None:
    assert _ok(plot_pyramid(2, 3, sides=4))


def test_pyramid_bad_sides() -> None:
    with pytest.raises(PlotError):
        plot_pyramid(2, 2, sides=2)


def test_cylinder_volume() -> None:
    import math

    r = plot_cylinder(1, 2)
    assert r.meta["volume"] == pytest.approx(2 * math.pi, abs=1e-3)
    assert _ok(r)


def test_sphere_volume() -> None:
    import math

    r = plot_sphere(3)
    assert r.meta["volume"] == pytest.approx(4 / 3 * math.pi * 27, abs=1e-2)
    assert _ok(r)


def test_sphere_bad() -> None:
    with pytest.raises(PlotError):
        plot_sphere(-1)


# ---- 四面体/三棱锥 ----


def test_tetrahedron_basic() -> None:
    """基本四面体：四个顶点构成正四面体。"""
    r = plot_tetrahedron([
        (0, 0, 0), (2, 0, 0), (1, 1.732, 0), (1, 0.577, 1.414),
    ])
    assert r.meta["type"] == "tetrahedron"
    assert len(r.meta["vertices"]) == 4
    assert _ok(r)


def test_tetrahedron_triangular_pyramid() -> None:
    """三棱锥 P-ABC：PA⊥底面ABC，AB=AC=2，∠BAC=90°，PA=2。"""
    # A为原点，AB沿x轴，AC沿y轴，PA沿z轴
    r = plot_tetrahedron(
        vertices=[
            (0, 0, 2),  # P
            (0, 0, 0),  # A
            (2, 0, 0),  # B
            (0, 2, 0),  # C
        ],
        labels=["P", "A", "B", "C"],
        title="三棱锥 P−ABC",
    )
    assert r.meta["labels"] == ["P", "A", "B", "C"]
    assert r.meta["type"] == "tetrahedron"
    assert _ok(r)


def test_tetrahedron_custom_edges() -> None:
    """自定义边集：只画部分边。"""
    r = plot_tetrahedron(
        vertices=[(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)],
        edges=[(0, 1), (0, 2), (0, 3), (1, 2)],
        labels=["O", "X", "Y", "Z"],
    )
    assert len(r.meta["edges"]) == 4
    assert _ok(r)


def test_tetrahedron_bad_vertices() -> None:
    """顶点数不为4应报错。"""
    with pytest.raises(PlotError):
        plot_tetrahedron([(0, 0, 0), (1, 0, 0)])


def test_tetrahedron_with_highlights() -> None:
    """高亮边和面。"""
    r = plot_tetrahedron(
        vertices=[(0, 0, 2), (0, 0, 0), (2, 0, 0), (0, 2, 0)],
        labels=["P", "A", "B", "C"],
        highlight_edges=[(0, 1)],  # PA 高亮（垂线）
        highlight_faces=[3],  # 底面 ABC 高亮
        title="三棱锥 P−ABC",
    )
    assert _ok(r)
