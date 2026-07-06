"""解析几何图形测试。"""

from __future__ import annotations

import pytest

from apex_graphics import (
    PlotError,
    plot_circle,
    plot_ellipse,
    plot_line,
    plot_parabola,
    plot_vectors,
    to_png,
)


def test_plot_circle() -> None:
    r = plot_circle((1, 2), 3)
    assert r.meta["radius"] == 3
    assert r.meta["center"] == (1, 2)
    assert to_png(r)[:4] == b"\x89PNG"


def test_circle_bad_radius() -> None:
    with pytest.raises(PlotError):
        plot_circle((0, 0), -1)


def test_plot_ellipse_foci_and_eccentricity() -> None:
    r = plot_ellipse(5, 3)  # a=5,b=3 -> c=4, e=0.8
    assert r.meta["eccentricity"] == pytest.approx(0.8)
    assert len(r.meta["foci"]) == 2
    assert r.meta["foci"][0] == pytest.approx((4.0, 0.0))


def test_ellipse_bad_params() -> None:
    with pytest.raises(PlotError):
        plot_ellipse(0, 3)


def test_plot_parabola_focus() -> None:
    r = plot_parabola(2, horizontal=True)  # y²=2px=4x -> focus (1,0)? p/2=1
    assert r.meta["focus"] == (1.0, 0.0)
    r2 = plot_parabola(2, horizontal=False)  # x²=2py -> focus (0,1)
    assert r2.meta["focus"] == (0.0, 1.0)


def test_parabola_zero_p() -> None:
    with pytest.raises(PlotError):
        plot_parabola(0)


def test_plot_line_slope_intercept() -> None:
    r = plot_line(slope=2, intercept=1)
    assert to_png(r)[:4] == b"\x89PNG"


def test_plot_line_two_points() -> None:
    r = plot_line(points=[(0, 0), (1, 2)])
    assert to_png(r)[:4] == b"\x89PNG"


def test_plot_line_vertical() -> None:
    r = plot_line(points=[(3, 0), (3, 5)])
    assert to_png(r)[:4] == b"\x89PNG"


def test_plot_line_no_args() -> None:
    with pytest.raises(PlotError):
        plot_line()


def test_plot_vectors() -> None:
    r = plot_vectors([(1, 2), (2, -1)], labels=["a", "b"])
    assert r.meta["count"] == 2
    assert to_png(r)[:4] == b"\x89PNG"


def test_plot_vectors_empty() -> None:
    with pytest.raises(PlotError):
        plot_vectors([])
