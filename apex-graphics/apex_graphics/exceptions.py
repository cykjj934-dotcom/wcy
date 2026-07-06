"""apex-graphics 自定义异常类。"""

from __future__ import annotations


class GraphicsError(Exception):
    """图形渲染异常基类。"""


class PlotError(GraphicsError):
    """绘图失败（表达式无法解析/求值等）。"""


class RenderError(GraphicsError):
    """渲染/导出失败。"""


class UnsupportedFormatError(GraphicsError):
    """不支持的输出格式。"""
