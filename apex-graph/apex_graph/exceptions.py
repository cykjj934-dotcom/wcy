"""apex-graph 自定义异常类。"""

from __future__ import annotations


class GraphError(Exception):
    """知识图谱子系统异常基类。"""


class EmptyGraphError(GraphError):
    """图谱为空，无法分析/渲染。"""


class NodeNotFoundError(GraphError):
    """图谱中找不到指定节点。"""


class NoPathError(GraphError):
    """两节点之间不存在路径。"""


class RendererNotAvailableError(GraphError):
    """渲染依赖（如 pyvis）未安装。"""
