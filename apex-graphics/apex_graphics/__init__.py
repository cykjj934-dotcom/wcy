"""apex-graphics — Project Apex v5 专业数学图形渲染引擎。

基于 matplotlib (Agg 后端) + SymPy。
Desmos/Brilliant 级别的专业数学渲染：
深色主题、抗锯齿、150+ DPI、渐近线检测、
关键点标注、隐函数、分段函数、3D 曲面等。

典型用法::

    from apex_graphics import plot_function, to_png
    result = plot_function("x**2 - 1")
    png_bytes = to_png(result)
    result.close()
"""

from __future__ import annotations

# 必须最先导入，确保 Agg 后端在任何 pyplot 之前设置。
from ._backend import (
    _APEX_COLORS,
    _CURVE_PALETTE,
    apex_style,
    apply_apex_style,
    get_apex_color,
    get_curve_color,
    plt as plt,  # 显式再导出：调用方经此切换 matplotlib 后端
)
from .auto_plot import (
    auto_plot,
    can_auto_plot,
    extract_function_expr,
    figure_json_for,
    normalize_math_text,
    recognize,
)
from .exceptions import (
    GraphicsError,
    PlotError,
    RenderError,
    UnsupportedFormatError,
)
from .function_plot import (
    plot_function,
    plot_functions,
    plot_implicit,
    plot_parametric,
    plot_piecewise,
    plot_polar,
)
from .geometry_plot import (
    plot_circle,
    plot_ellipse,
    plot_hyperbola,
    plot_line,
    plot_parabola,
    plot_triangle,
    plot_vectors,
)
from .spec_plot import plot_spec
from .models import (
    Asymptote,
    KeyPoint,
    KeyPointType,
    OutputFormat,
    PlotMetadata,
    PlotResult,
)
from .renderer import close_all, save, to_png, to_svg
from .solid_plot import (
    plot_cuboid,
    plot_cylinder,
    plot_pyramid,
    plot_sphere,
    plot_tetrahedron,
)
from .stats_plot import (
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

__all__ = [
    # Backend/样式
    "apply_apex_style",
    "apex_style",
    "get_apex_color",
    "get_curve_color",
    "_APEX_COLORS",
    "_CURVE_PALETTE",
    # 异常
    "GraphicsError",
    "PlotError",
    "RenderError",
    "UnsupportedFormatError",
    # 数据模型
    "Asymptote",
    "KeyPoint",
    "KeyPointType",
    "OutputFormat",
    "PlotMetadata",
    "PlotResult",
    # 函数绘图
    "plot_function",
    "plot_functions",
    "plot_implicit",
    "plot_parametric",
    "plot_piecewise",
    "plot_polar",
    # 几何绘图
    "plot_triangle",
    "plot_circle",
    "plot_ellipse",
    "plot_hyperbola",
    "plot_parabola",
    "plot_line",
    "plot_vectors",
    # 结构化规格渲染（立体/平面几何真题级配图）
    "plot_spec",
    # 立体几何
    "plot_cuboid",
    "plot_cylinder",
    "plot_pyramid",
    "plot_sphere",
    "plot_tetrahedron",
    # 统计图
    "bar_chart",
    "box_plot",
    "heatmap",
    "histogram",
    "line_chart",
    "pie_chart",
    "plot_normal_distribution",
    "plot_binomial_distribution",
    "scatter_plot",
    # 自动绘图
    "auto_plot",
    "can_auto_plot",
    "extract_function_expr",
    "figure_json_for",
    "normalize_math_text",
    "recognize",
    # 渲染
    "to_png",
    "to_svg",
    "save",
    "close_all",
]

__version__ = "0.3.0"
