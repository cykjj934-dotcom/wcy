"""函数图像与渲染测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_graphics import (
    KeyPointType,
    OutputFormat,
    PlotError,
    UnsupportedFormatError,
    plot_function,
    plot_functions,
    save,
    to_png,
    to_svg,
)


def test_plot_function_returns_result() -> None:
    r = plot_function("x**2 - 1")
    assert r.figure is not None
    assert r.meta["expr"] == "x**2 - 1"


def test_key_points_zeros_and_extremum() -> None:
    r = plot_function("x**2 - 1", x_range=(-3, 3))
    kinds = {p.kind for p in r.key_points}
    assert KeyPointType.ZERO in kinds  # 零点 x=±1
    assert KeyPointType.EXTREMUM_MIN in kinds  # 极小值 (0,-1)
    zeros = sorted(p.x for p in r.key_points if p.kind is KeyPointType.ZERO)
    assert zeros == pytest.approx([-1.0, 1.0])


def test_render_png() -> None:
    r = plot_function("sin(x)")
    data = to_png(r)
    assert isinstance(data, bytes)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"  # PNG 魔数


def test_render_svg() -> None:
    r = plot_function("x**2")
    svg = to_svg(r)
    assert "<svg" in svg


def test_save_png(tmp_path: Path) -> None:
    r = plot_function("x**3")
    out = save(r, tmp_path / "cubic.png")
    assert out.exists()
    assert out.read_bytes()[:4] == b"\x89PNG"


def test_save_svg_by_extension(tmp_path: Path) -> None:
    r = plot_function("x")
    out = save(r, tmp_path / "line.svg")
    assert out.exists()
    assert "<svg" in out.read_text(encoding="utf-8")


def test_save_explicit_format(tmp_path: Path) -> None:
    r = plot_function("x")
    out = save(r, tmp_path / "fig", fmt=OutputFormat.PNG)
    assert out.read_bytes()[:4] == b"\x89PNG"


def test_unsupported_format(tmp_path: Path) -> None:
    r = plot_function("x")
    with pytest.raises(UnsupportedFormatError):
        save(r, tmp_path / "x.gif")


def test_plot_multiple_functions() -> None:
    r = plot_functions(["sin(x)", "cos(x)"], labels=["正弦", "余弦"])
    assert r.meta["count"] == 2
    png = to_png(r)
    assert png[:4] == b"\x89PNG"


def test_plot_functions_empty_raises() -> None:
    with pytest.raises(PlotError):
        plot_functions([])


def test_bad_expression_raises() -> None:
    with pytest.raises(PlotError):
        plot_function(")(+*")


def test_trig_and_log_and_abs() -> None:
    for expr in ["tan(x)", "log(x)", "Abs(x)", "exp(x)", r"\sqrt{x}"]:
        r = plot_function(expr, x_range=(-5, 5))
        assert to_png(r)[:4] == b"\x89PNG"


def test_no_key_points_option() -> None:
    r = plot_function("x**2 - 1", mark_key_points=False)
    assert r.key_points == []
