"""apex-graphics 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class OutputFormat(str, Enum):
    """图形输出格式。"""

    PNG = "png"
    SVG = "svg"


class KeyPointType(str, Enum):
    """函数图像上的关键点类型。"""

    ZERO = "零点"
    EXTREMUM_MAX = "极大值"
    EXTREMUM_MIN = "极小值"
    Y_INTERCEPT = "y轴截距"
    INTERSECTION = "交点"
    INFLECTION = "拐点"


@dataclass(slots=True)
class KeyPoint:
    """关键点。"""

    x: float
    y: float
    kind: KeyPointType
    label: str = ""


@dataclass(slots=True)
class PlotResult:
    """绘图结果（持有 matplotlib Figure 与元数据）。"""

    figure: object  # matplotlib.figure.Figure
    key_points: list[KeyPoint] = field(default_factory=list)
    title: str = ""
    meta: dict = field(default_factory=dict)

    def close(self) -> None:
        """释放 Figure 资源。"""
        from ._backend import plt

        plt.close(self.figure)
