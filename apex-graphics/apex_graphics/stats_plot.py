"""统计图表：柱状图、折线图、饼图、散点图、直方图、箱线图、热力图。

用于学习数据可视化（错题分布、正确率趋势、知识点掌握度等）。"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from ._backend import plt
from .exceptions import PlotError
from .models import PlotResult


def bar_chart(
    labels: Sequence[str], values: Sequence[float], *, title: str = "柱状图",
    xlabel: str = "", ylabel: str = "", horizontal: bool = False,
) -> PlotResult:
    """柱状图 / 条形图。"""
    if len(labels) != len(values):
        raise PlotError("labels 与 values 长度不一致。")
    fig, ax = plt.subplots(figsize=(7, 4.5))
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
    fig, ax = plt.subplots(figsize=(7, 4.5))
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
    fig, ax = plt.subplots(figsize=(6, 6))
    wedge = {"width": 0.4} if donut else {}
    ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90, wedgeprops=wedge)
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
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.scatter(x, y, color="#E76F51", alpha=0.7)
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
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.hist(data, bins=bins, color="#457B9D", edgecolor="white")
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
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.boxplot(data)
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
    fig, ax = plt.subplots(figsize=(7, 5.5))
    im = ax.imshow(arr, cmap="YlGnBu", aspect="auto")
    fig.colorbar(im, ax=ax)
    if row_labels:
        ax.set_yticks(range(len(row_labels)), labels=row_labels)
    if col_labels:
        ax.set_xticks(range(len(col_labels)), labels=col_labels)
    ax.set_title(title)
    fig.tight_layout()
    return PlotResult(fig, [], title, {"shape": arr.shape})


def _label(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title)
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
