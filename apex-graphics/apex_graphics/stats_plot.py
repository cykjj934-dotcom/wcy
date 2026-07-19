"""统计图表：柱状图、折线图、饼图、散点图、直方图、箱线图、热力图、概率分布。

用于学习数据可视化（错题分布、正确率趋势、知识点掌握度等）与
概率统计题配图（正态分布、二项分布）。

所有函数都在 ``apex_style`` 主题内创建 Figure——旧实现漏了这一层，
统计图渲染成白底黑字，与整站深色 UI/其他配图完全割裂。
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from ._backend import apex_style, get_apex_color, plt
from .exceptions import PlotError
from .models import PlotResult


def _styled_subplots(figsize: tuple[float, float], *, dark: bool = True, dpi: int = 200):
    """在 Apex 主题内创建 fig/ax（统计图统一入口）。"""
    with apex_style(dark=dark, dpi=dpi):
        fig, ax = plt.subplots(figsize=figsize)
        ax.set_facecolor(get_apex_color("axes_bg"))
    return fig, ax


def bar_chart(
    labels: Sequence[str], values: Sequence[float], *, title: str = "柱状图",
    xlabel: str = "", ylabel: str = "", horizontal: bool = False,
) -> PlotResult:
    """柱状图 / 条形图。"""
    if len(labels) != len(values):
        raise PlotError("labels 与 values 长度不一致。")
    fig, ax = _styled_subplots((7, 4.5))
    if horizontal:
        ax.barh(labels, values, color="#457B9D")
    else:
        ax.bar(labels, values, color="#457B9D")
    _label(ax, title, xlabel, ylabel)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"n": len(values)})


def line_chart(
    x: Sequence[float], y: Sequence[float], *, title: str = "折线图",
    xlabel: str = "", ylabel: str = "", marker: str = "o",
) -> PlotResult:
    """折线图（如正确率趋势）。"""
    if len(x) != len(y):
        raise PlotError("x 与 y 长度不一致。")
    fig, ax = _styled_subplots((7, 4.5))
    ax.plot(x, y, marker=marker, color="#2A9D8F", linewidth=2)
    ax.grid(True, linestyle="--", alpha=0.4)
    _label(ax, title, xlabel, ylabel)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"n": len(y)})


def pie_chart(
    labels: Sequence[str], values: Sequence[float], *, title: str = "饼图", donut: bool = False
) -> PlotResult:
    """饼图 / 环形图（如错题分布）。"""
    if len(labels) != len(values):
        raise PlotError("labels 与 values 长度不一致。")
    if any(v < 0 for v in values) or sum(values) <= 0:
        raise PlotError("饼图数值必须非负且总和为正。")
    with apex_style(dpi=200):
        fig, ax = plt.subplots(figsize=(6, 6))
        wedge = {"width": 0.4} if donut else {}
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90,
               wedgeprops=wedge,
               textprops={"color": get_apex_color("text")})
        ax.set_title(title)
        ax.set_aspect("equal")
        fig.tight_layout()
    return PlotResult(fig, [], title, {"n": len(values)})


def scatter_plot(
    x: Sequence[float], y: Sequence[float], *, title: str = "散点图",
    xlabel: str = "", ylabel: str = "",
) -> PlotResult:
    """散点图。"""
    if len(x) != len(y):
        raise PlotError("x 与 y 长度不一致。")
    fig, ax = _styled_subplots((7, 5))
    ax.scatter(x, y, color="#E76F51", alpha=0.75)
    ax.grid(True, linestyle="--", alpha=0.4)
    _label(ax, title, xlabel, ylabel)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"n": len(y)})


def histogram(
    data: Sequence[float], *, bins: int = 10, title: str = "直方图",
    xlabel: str = "", ylabel: str = "频数",
) -> PlotResult:
    """直方图。"""
    if not data:
        raise PlotError("数据为空。")
    fig, ax = _styled_subplots((7, 4.5))
    ax.hist(data, bins=bins, color="#457B9D",
            edgecolor=get_apex_color("axes_bg"))
    _label(ax, title, xlabel, ylabel)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"n": len(data)})


def box_plot(
    data: Sequence[Sequence[float]], *, labels: Sequence[str] | None = None,
    title: str = "箱线图",
) -> PlotResult:
    """箱线图（多组数据分布对比）。"""
    if not data:
        raise PlotError("数据为空。")
    fig, ax = _styled_subplots((7, 4.5))
    box = ax.boxplot(data, patch_artist=True)
    for patch in box["boxes"]:
        patch.set(facecolor="#457B9D", alpha=0.6)
    for key in ("whiskers", "caps", "medians", "fliers"):
        for artist in box.get(key, []):
            artist.set(color=get_apex_color("text_dim"))
    if labels:
        ax.set_xticks(range(1, len(labels) + 1))
        ax.set_xticklabels(list(labels))
    ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"groups": len(data)})


def heatmap(
    matrix: Sequence[Sequence[float]], *, row_labels: Sequence[str] | None = None,
    col_labels: Sequence[str] | None = None, title: str = "掌握度热力图",
) -> PlotResult:
    """热力图（如知识点掌握度）。"""
    arr = np.asarray(matrix, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise PlotError("热力图需要非空二维矩阵。")
    fig, ax = _styled_subplots((7, 5.5))
    im = ax.imshow(arr, cmap="YlGnBu", aspect="auto")
    fig.colorbar(im, ax=ax)
    if row_labels:
        ax.set_yticks(range(len(row_labels)), labels=row_labels)
    if col_labels:
        ax.set_xticks(range(len(col_labels)), labels=col_labels)
    ax.set_title(title)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"shape": arr.shape})


def plot_normal_distribution(
    mu: float = 0.0,
    sigma: float = 1.0,
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """正态分布 N(μ, σ²) 密度曲线，带 μ±σ / μ±2σ 区间着色与 3σ 原则标注。

    高考概率统计常考"正态分布区间概率"，图上直接给出 68.3%/95.4% 区间。
    """
    if sigma <= 0:
        raise PlotError("σ 必须为正数。")
    xs = np.linspace(mu - 4 * sigma, mu + 4 * sigma, 600)
    pdf = np.exp(-((xs - mu) ** 2) / (2 * sigma**2)) / (sigma * np.sqrt(2 * np.pi))

    fig, ax = _styled_subplots((7.5, 4.8), dark=dark, dpi=dpi)
    ax.plot(xs, pdf, color=get_apex_color("curve_primary"), linewidth=2.5, zorder=4)

    # μ±2σ（浅）与 μ±σ（深）区间
    for k, alpha, pct in ((2, 0.12, "95.4%"), (1, 0.22, "68.3%")):
        seg = (xs >= mu - k * sigma) & (xs <= mu + k * sigma)
        ax.fill_between(xs[seg], pdf[seg], color=get_apex_color("curve_primary"),
                        alpha=alpha, zorder=2)
    peak = float(pdf.max())
    ax.annotate("68.3%", (mu, peak * 0.42), ha="center", fontsize=11,
                fontweight="bold", color=get_apex_color("text"))
    ax.annotate("95.4%", (mu + 1.5 * sigma, peak * 0.12), ha="center", fontsize=10,
                color=get_apex_color("text_dim"))

    # μ 与 μ±σ 竖线
    ax.axvline(mu, color=get_apex_color("label"), linestyle="--", linewidth=1.2, alpha=0.8)
    for x_val, lbl in ((mu, "μ"), (mu - sigma, "μ−σ"), (mu + sigma, "μ+σ"),
                       (mu - 2 * sigma, "μ−2σ"), (mu + 2 * sigma, "μ+2σ")):
        ax.annotate(lbl, (x_val, -peak * 0.06), ha="center", fontsize=10,
                    color=get_apex_color("text_dim"), annotation_clip=False)
    ax.set_xticks([mu + k * sigma for k in (-3, -2, -1, 0, 1, 2, 3)])
    ax.set_xticklabels([f"{mu + k * sigma:g}" for k in (-3, -2, -1, 0, 1, 2, 3)])
    ax.set_ylim(bottom=0)
    ax.set_title(title or f"正态分布 N({mu:g}, {sigma:g}²)", pad=14)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(),
                      {"type": "normal", "mu": mu, "sigma": sigma})


def plot_binomial_distribution(
    n: int,
    p: float,
    *,
    title: str | None = None,
    dark: bool = True,
    dpi: int = 200,
) -> PlotResult:
    """二项分布 B(n, p) 概率质量图（茎状图），标注期望 E(X)=np。"""
    if n < 1 or not (0 < p < 1):
        raise PlotError("需要 n ≥ 1 且 0 < p < 1。")
    from math import comb
    ks = np.arange(0, n + 1)
    pmf = np.array([comb(n, int(k)) * p**k * (1 - p) ** (n - k) for k in ks])

    fig, ax = _styled_subplots((7.5, 4.8), dark=dark, dpi=dpi)
    ax.vlines(ks, 0, pmf, color=get_apex_color("curve_primary"), linewidth=2.2, zorder=3)
    ax.scatter(ks, pmf, color=get_apex_color("curve_primary"), s=34, zorder=4)

    mean = n * p
    ax.axvline(mean, color=get_apex_color("label"), linestyle="--",
               linewidth=1.2, alpha=0.8)
    ax.annotate(f"E(X)={mean:g}", (mean, float(pmf.max()) * 1.02),
                ha="center", fontsize=11, fontweight="bold",
                color=get_apex_color("label"))
    if n <= 20:
        ax.set_xticks(ks)
    ax.set_ylim(0, float(pmf.max()) * 1.15)
    ax.set_xlabel("k", fontsize=12)
    ax.set_ylabel("P(X=k)", fontsize=12)
    ax.set_title(title or f"二项分布 B({n}, {p:g})", pad=14)
    fig.tight_layout()
    return PlotResult(fig, [], ax.get_title(),
                      {"type": "binomial", "n": n, "p": p, "mean": mean})


def _label(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title)
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
