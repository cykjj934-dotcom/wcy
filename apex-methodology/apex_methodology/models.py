"""apex-methodology 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MethodCategory(str, Enum):
    """解题方法大类。"""

    ALGEBRA = "代数类"  # 换元/配方/因式分解/待定系数/分类讨论/分离参数
    GEOMETRY = "几何类"  # 数形结合/辅助线/坐标法/向量法/几何变换
    GENERAL = "通用类"  # 特殊值/排除/反证/数学归纳/构造

    @property
    def label(self) -> str:
        return self.value


@dataclass(slots=True)
class MethodInfo:
    """一种解题方法的静态信息。"""

    name: str
    category: MethodCategory
    description: str = ""
    scenario: str = ""  # 适用场景

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category.value,
            "description": self.description,
            "scenario": self.scenario,
        }


@dataclass(slots=True)
class MethodUsage:
    """某方法在题库中的使用统计。"""

    name: str
    category: MethodCategory
    count: int = 0
    question_ids: list[int] = field(default_factory=list)
    frequency: float = 0.0  # 占总方法使用次数的比例 0-1

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category.value,
            "count": self.count,
            "question_ids": list(self.question_ids),
            "frequency": round(self.frequency, 4),
        }


@dataclass(slots=True)
class Methodology:
    """某一类题的解题方法论。"""

    category: str
    problem_types: list[str] = field(default_factory=list)
    methods: list[MethodUsage] = field(default_factory=list)
    general_steps: list[str] = field(default_factory=list)
    pitfalls: list[str] = field(default_factory=list)
    example_question_ids: list[int] = field(default_factory=list)
    optimization_tips: list[str] = field(default_factory=list)
    source: str = "local"  # ai / local

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "problem_types": list(self.problem_types),
            "methods": [m.to_dict() for m in self.methods],
            "general_steps": list(self.general_steps),
            "pitfalls": list(self.pitfalls),
            "example_question_ids": list(self.example_question_ids),
            "optimization_tips": list(self.optimization_tips),
            "source": self.source,
        }


@dataclass(slots=True)
class SolutionComparison:
    """一种解法在多维度上的评估（用于方法对比）。

    speed/generality 越大越好；computation/error_risk 越小越好（1-5）。
    """

    method: str
    speed: int = 3  # 求解速度（越大越快）
    generality: int = 3  # 通用性（越大越通用）
    computation: int = 3  # 计算量（越小越省）
    error_risk: int = 3  # 易错程度（越小越稳）
    applicable_condition: str = ""
    is_optimal: bool = False

    @property
    def overall(self) -> float:
        """综合评分（速度+通用+省算+稳），越大越好。"""
        return self.speed + self.generality + (6 - self.computation) + (6 - self.error_risk)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "speed": self.speed,
            "generality": self.generality,
            "computation": self.computation,
            "error_risk": self.error_risk,
            "applicable_condition": self.applicable_condition,
            "is_optimal": self.is_optimal,
            "overall": self.overall,
        }


@dataclass(slots=True)
class MethodComparison:
    """同一道题的多解法对比。"""

    question_id: int
    comparisons: list[SolutionComparison] = field(default_factory=list)
    fastest: str = ""
    most_general: str = ""
    least_computation: str = ""
    least_error_prone: str = ""
    recommendation: str = ""
    source: str = "local"

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "comparisons": [c.to_dict() for c in self.comparisons],
            "fastest": self.fastest,
            "most_general": self.most_general,
            "least_computation": self.least_computation,
            "least_error_prone": self.least_error_prone,
            "recommendation": self.recommendation,
            "source": self.source,
        }


@dataclass(slots=True)
class ThinkingModel:
    """通用解题思维模型。"""

    name: str
    description: str
    when_to_use: str
    example: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "when_to_use": self.when_to_use,
            "example": self.example,
        }


@dataclass(slots=True)
class MethodologyCard:
    """方法论库中的一张卡片。"""

    category: str
    title: str
    methodology: Methodology

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "title": self.title,
            "methodology": self.methodology.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MethodologyCard":
        m = data.get("methodology", {})
        methodology = Methodology(
            category=str(m.get("category", data.get("category", ""))),
            problem_types=list(m.get("problem_types", [])),
            methods=[
                MethodUsage(
                    name=str(u.get("name", "")),
                    category=MethodCategory(u.get("category", MethodCategory.GENERAL.value)),
                    count=int(u.get("count", 0)),
                    question_ids=list(u.get("question_ids", [])),
                    frequency=float(u.get("frequency", 0.0)),
                )
                for u in m.get("methods", [])
            ],
            general_steps=list(m.get("general_steps", [])),
            pitfalls=list(m.get("pitfalls", [])),
            example_question_ids=list(m.get("example_question_ids", [])),
            optimization_tips=list(m.get("optimization_tips", [])),
            source=str(m.get("source", "local")),
        )
        return cls(
            category=str(data.get("category", "")),
            title=str(data.get("title", "")),
            methodology=methodology,
        )
