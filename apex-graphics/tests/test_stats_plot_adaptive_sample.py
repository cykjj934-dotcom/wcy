"""stats_plot.py 与 adaptive_sample.py 的测试补齐（不修改任何生产源码）。"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

from pathlib import Path

import numpy as np
import pytest
import sympy as sp

from apex_graphics import PlotError, save, to_png
from apex_graphics.adaptive_sample import adaptive_sample
from apex_graphics.models import PlotResult
from apex_graphics.stats_plot import (
    bar_chart,
    box_plot,
    heatmap,
    histogram,
    line_chart,
    pie_chart,
    plot_binomial_distribution,
    plot_normal_distribution,
    scatter_plot,
)


# ── stats_plot：正常数据/产物 ──
def test_bar_chart_returns_result_and_meta():
    r = bar_chart(["甲", "乙", "丙"], [3.0, 7.0, 5.0], title="正确率")
    assert isinstance(r, PlotResult)
    assert r.figure is not None
    assert r.meta["n"] == 3
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_bar_chart_horizontal():
    r = bar_chart(["a", "b"], [1.0, 2.0], horizontal=True)
    assert isinstance(r, PlotResult)
    assert len(to_png(r)) > 0
    r.close()


def test_line_chart_returns_result():
    r = line_chart([1, 2, 3, 4], [10, 12, 11, 15], title="成绩趋势", xlabel="周", ylabel="分")
    assert isinstance(r, PlotResult)
    assert r.meta["n"] == 4
    assert r.title == "成绩趋势"
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_pie_chart_normal_and_donut():
    r = pie_chart(["对", "错"], [8.0, 2.0])
    assert isinstance(r, PlotResult)
    assert r.meta["n"] == 2
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()
    d = pie_chart(["x", "y", "z"], [1.0, 1.0, 2.0], donut=True)
    assert isinstance(d, PlotResult)
    d.close()


def test_scatter_plot_returns_result():
    r = scatter_plot([1.0, 2.0, 3.0], [3.0, 1.0, 4.0], title="散点")
    assert isinstance(r, PlotResult)
    assert r.meta["n"] == 3
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_histogram_returns_result():
    r = histogram([1, 2, 2, 3, 3, 3, 4, 4, 5], bins=5)
    assert isinstance(r, PlotResult)
    assert r.meta["n"] == 9
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_box_plot_returns_result():
    r = box_plot([[1, 2, 3, 4], [10, 11, 12, 13, 14]], labels=["A 班", "B 班"])
    assert isinstance(r, PlotResult)
    assert r.meta["groups"] == 2
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_box_plot_without_labels():
    r = box_plot([[1, 2, 3], [4, 5, 6]])
    assert isinstance(r, PlotResult)
    assert r.meta["groups"] == 2
    r.close()


def test_heatmap_returns_result():
    r = heatmap(
        [[0.1, 0.9], [0.4, 0.6]],
        row_labels=["知识点1", "知识点2"],
        col_labels=["前测", "后测"],
    )
    assert isinstance(r, PlotResult)
    assert r.meta["shape"] == (2, 2)
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_normal_distribution_default():
    r = plot_normal_distribution()
    assert isinstance(r, PlotResult)
    assert r.meta["type"] == "normal"
    assert r.meta["mu"] == 0.0
    assert r.meta["sigma"] == 1.0
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_normal_distribution_custom_mu_sigma():
    r = plot_normal_distribution(mu=2.0, sigma=3.0, dark=False)
    assert r.meta["mu"] == 2.0
    assert r.meta["sigma"] == 3.0
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


def test_binomial_distribution_default():
    r = plot_binomial_distribution(10, 0.5)
    assert isinstance(r, PlotResult)
    assert r.meta["type"] == "binomial"
    assert r.meta["n"] == 10
    assert r.meta["p"] == 0.5
    assert r.meta["mean"] == pytest.approx(5.0)
    assert to_png(r)[:4] == b"\x89PNG"
    r.close()


# ── stats_plot：边界 / 异常路径 ──
def test_bar_chart_length_mismatch_raises():
    with pytest.raises(PlotError):
        bar_chart(["a", "b", "c"], [1.0, 2.0])


def test_line_chart_length_mismatch_raises():
    with pytest.raises(PlotError):
        line_chart([1, 2, 3], [4, 5])


def test_scatter_plot_length_mismatch_raises():
    with pytest.raises(PlotError):
        scatter_plot([1.0, 2.0], [3.0])


def test_pie_chart_length_mismatch_raises():
    with pytest.raises(PlotError):
        pie_chart(["a", "b"], [1.0])


def test_pie_chart_negative_value_raises():
    with pytest.raises(PlotError):
        pie_chart(["a", "b"], [1.0, -2.0])


def test_pie_chart_zero_sum_raises():
    with pytest.raises(PlotError):
        pie_chart(["a", "b"], [0.0, 0.0])


def test_histogram_empty_raises():
    with pytest.raises(PlotError):
        histogram([])


def test_box_plot_empty_raises():
    with pytest.raises(PlotError):
        box_plot([])


def test_heatmap_1d_raises():
    with pytest.raises(PlotError):
        heatmap([1, 2, 3])


def test_heatmap_empty_raises():
    with pytest.raises(PlotError):
        heatmap([])


def test_normal_distribution_nonpositive_sigma_raises():
    with pytest.raises(PlotError):
        plot_normal_distribution(sigma=0.0)
    with pytest.raises(PlotError):
        plot_normal_distribution(sigma=-1.0)


def test_binomial_distribution_invalid_args_raises():
    with pytest.raises(PlotError):
        plot_binomial_distribution(0, 0.5)
    with pytest.raises(PlotError):
        plot_binomial_distribution(10, 0.0)
    with pytest.raises(PlotError):
        plot_binomial_distribution(10, 1.0)


# ── stats_plot：文件落盘（tmp_path）──
def test_stats_png_save_to_tmp_path(tmp_path: Path):
    r = line_chart([0, 1, 2], [0, 1, 4])
    out = save(r, tmp_path / "line.png")
    assert out.exists()
    assert out.read_bytes()[:4] == b"\x89PNG"
    r.close()


# ── adaptive_sample：正常数据 / 产物 ──
def test_adaptive_sample_smooth_function():
    x = sp.Symbol("x")
    xs, ys, asymptotes = adaptive_sample(x**2, x, -2.0, 2.0)
    assert xs.shape == ys.shape
    assert xs.ndim == 1 and xs.size > 1
    assert np.isfinite(ys).all()
    assert xs[0] == pytest.approx(-2.0, abs=1e-6)
    assert xs[-1] == pytest.approx(2.0, abs=1e-6)
    assert asymptotes == []


def test_adaptive_sample_constant_function():
    x = sp.Symbol("x")
    xs, ys, asymptotes = adaptive_sample(sp.Integer(5), x, -1.0, 1.0)
    assert xs.shape == ys.shape
    assert np.allclose(ys, 5.0)
    assert asymptotes == []


def test_adaptive_sample_pole_detected():
    x = sp.Symbol("x")
    xs, ys, asymptotes = adaptive_sample(sp.tan(x), x, 0.0, 4.0)
    assert xs.shape == ys.shape
    assert len(asymptotes) >= 1
    # tan(x) 在 (0,4) 内的渐近线位于 π/2≈1.57（π/2 + kπ）
    assert any(abs(p - np.pi / 2) < 0.1 for p in asymptotes)
    assert np.isnan(ys).any()


def test_adaptive_sample_point_budget_bound():
    x = sp.Symbol("x")
    xs, ys, _ = adaptive_sample(sp.exp(x), x, -10.0, 10.0)
    assert xs.size <= 5000
