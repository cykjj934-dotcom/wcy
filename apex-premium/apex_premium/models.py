"""apex-premium 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PremiumType(str, Enum):
    """好题类型。"""

    CLASSIC = "经典题"  # 典型代表题
    MOTHER = "母题"  # 能衍生大量变式
    TECHNIQUE = "技巧题"  # 解题技巧强
    TRAP = "陷阱题"  # 容易掉坑
    COMPREHENSIVE = "综合题"  # 多知识点融合
    FINALE = "压轴题"  # 高难度大题


@dataclass(slots=True)
class PremiumAnalysis:
    """好题深度分析。"""

    question_id: int
    background: str = ""  # 题目背景与出处
    core_knowledge: list[str] = field(default_factory=list)  # 核心知识点
    solutions: list[dict[str, str]] = field(default_factory=list)  # 多种解法 [{name, content}]
    optimal_solution: str = ""  # 最优解分析
    approach: str = ""  # 解题思路和突破口
    common_errors: list[str] = field(default_factory=list)  # 常见错误和陷阱
    variants: list[str] = field(default_factory=list)  # 变式拓展
    related_questions: list[int] = field(default_factory=list)  # 同类题
    methodology: str = ""  # 解题方法论总结
    source: str = "local"  # local / ai

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "background": self.background,
            "core_knowledge": self.core_knowledge,
            "solutions": self.solutions,
            "optimal_solution": self.optimal_solution,
            "approach": self.approach,
            "common_errors": self.common_errors,
            "variants": self.variants,
            "related_questions": self.related_questions,
            "methodology": self.methodology,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PremiumAnalysis":
        return cls(
            question_id=int(data["question_id"]),
            background=data.get("background", ""),
            core_knowledge=list(data.get("core_knowledge", [])),
            solutions=list(data.get("solutions", [])),
            optimal_solution=data.get("optimal_solution", ""),
            approach=data.get("approach", ""),
            common_errors=list(data.get("common_errors", [])),
            variants=list(data.get("variants", [])),
            related_questions=list(data.get("related_questions", [])),
            methodology=data.get("methodology", ""),
            source=data.get("source", "local"),
        )


@dataclass(slots=True)
class PremiumEntry:
    """典藏库中的一道好题。"""

    question_id: int
    content: str
    category: str
    difficulty: float
    quality_score: float
    rating: int  # 五星评分 1-5
    premium_types: list[PremiumType] = field(default_factory=list)
    has_analysis: bool = False


@dataclass(slots=True)
class PremiumFilter:
    """好题筛选条件。"""

    premium_type: PremiumType | None = None
    category: str | None = None
    min_difficulty: float | None = None
    min_rating: int | None = None
    collection: str | None = None


@dataclass(slots=True)
class PremiumStats:
    """好题统计。"""

    total: int
    by_type: dict[str, int]
    by_category: dict[str, int]
    week_added: int
    month_added: int
    analyzed_count: int
    avg_rating: float
