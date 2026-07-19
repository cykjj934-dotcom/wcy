"""apex-graph 自定义异常类。"""

from __future__ import annotations


class GraphError(Exception):
    """知识图谱子系统异常基类。"""


class EmptyGraphError(GraphError):
    """图谱为空，无法分析。"""
