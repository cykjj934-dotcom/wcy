"""apex-graphics 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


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
    X_INTERCEPT = "x轴截距"
    INTERSECTION = "交点"
    INFLECTION = "拐点"
    DISCONTINUITY = "间断点"


@dataclass(slots=True)
class KeyPoint:
    """关键点。"""
    x: float
    y: float
    kind: KeyPointType
    label: str = ""


@dataclass(slots=True)
class Asymptote:
    """渐近线信息。"""
    type: str  # "vertical", "horizontal", "slant"
    value: float  # x=value 或 y=value
    slope: float | None = None  # 斜渐近线的斜率
    intercept: float | None = None  # 斜渐近线的截距
    label: str = ""


@dataclass(slots=True)
class PlotMetadata:
    """绘图元数据。"""
    expression: str = ""
    x_range: tuple[float, float] = (-10, 10)
    y_range: tuple[float, float] | None = None
    key_points: list[dict[str, Any]] = field(default_factory=list)
    asymptotes: list[dict[str, Any]] = field(default_factory=list)
    domain_warnings: list[str] = field(default_factory=list)
    piece_count: int = 1


@dataclass(slots=True)
class PlotResult:
    """绘图结果（持有 matplotlib Figure 与元数据）。"""
    figure: object  # matplotlib.figure.Figure
    key_points: list[KeyPoint] = field(default_factory=list)
    title: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
    metadata: PlotMetadata | None = None

    def close(self) -> None:
        """释放 Figure 资源。"""
        from ._backend import plt
        plt.close(self.figure)

    def to_dict(self) -> dict[str, Any]:
        """将元数据导出为可 JSON 序列化的字典。"""
        result: dict[str, Any] = {
            "title": self.title,
            "meta": self.meta,
        }
        if self.key_points:
            result["key_points"] = [
                {"x": kp.x, "y": kp.y, "kind": kp.kind.value, "label": kp.label}
                for kp in self.key_points
            ]
        if self.metadata:
            result["metadata"] = {
                "expression": self.metadata.expression,
                "x_range": list(self.metadata.x_range),
                "y_range": list(self.metadata.y_range) if self.metadata.y_range else None,
                "key_points": self.metadata.key_points,
                "asymptotes": self.metadata.asymptotes,
                "domain_warnings": self.metadata.domain_warnings,
            }
        return result
