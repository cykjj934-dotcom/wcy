"""apex-graphics — Project Apex 数学图形渲染。

100% 本地生成数学图形（断网可用）：函数图像、解析几何、立体几何、统计图，
以及题目配图自动生成。基于 matplotlib（Agg 后端）+ SymPy。

典型用法::

    from apex_graphics import plot_function, to_png
    result = plot_function("x**2 - 1")     # 自动标注零点/极值
    png_bytes = to_png(result)
    result.close()
"""

from __future__ import annotations

# 必须最先导入，确保 Agg 后端在任何 pyplot 之前设置。
from ._backend import plt  # noqa: F401
from .auto_plot import auto_plot, can_auto_plot, extract_function_expr
from .exceptions import (
    GraphicsError,
    PlotError,
    RenderError,
    UnsupportedFormatError,
)
from .function_plot import plot_function, plot_functions
from .geometry_plot import (
    plot_circle,
    plot_ellipse,
    plot_line,
    plot_parabola,
    plot_vectors,
)
from .models import KeyPoint, KeyPointType, OutputFormat, PlotResult
from .renderer import close_all, save, to_png, to_svg
from .solid_plot import plot_cuboid, plot_cylinder, plot_pyramid, plot_sphere
from .stats_plot import (
    bar_chart,
    box_plot,
    heatmap,
    histogram,
    line_chart,
    pie_chart,
    scatter_plot,
)

__all__ = [
    "GraphicsError",
    "KeyPoint",
    "KeyPointType",
    "OutputFormat",
    "PlotError",
    "PlotResult",
    "RenderError",
    "UnsupportedFormatError",
    "auto_plot",
    "bar_chart",
    "box_plot",
    "can_auto_plot",
    "close_all",
    "extract_function_expr",
    "heatmap",
    "histogram",
    "line_chart",
    "pie_chart",
    "plot_circle",
    "plot_cuboid",
    "plot_cylinder",
    "plot_ellipse",
    "plot_function",
    "plot_functions",
    "plot_line",
    "plot_parabola",
    "plot_pyramid",
    "plot_sphere",
    "plot_vectors",
    "save",
    "scatter_plot",
    "to_png",
    "to_svg",
]

__version__ = "0.1.0"
