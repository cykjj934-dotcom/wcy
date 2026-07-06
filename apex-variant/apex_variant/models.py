"""apex-variant 数据模型与枚举。

涵盖错因、变式类型、候选变式题、求解校验、质量评估与生成结果。所有模型均为
``@dataclass(slots=True)``，与 apex-deepseek / apex-math 的风格保持一致。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class VariantType(str, Enum):
    """变式策略类型（与错因一一对应）。

    每种类型对应「错因分类与变式策略」表中的一行：靶向考察相同易错逻辑，但通过
    不同手段改变题目形式。
    """

    FORMULA_SCENE = "公式应用场景变换"  # 公式记错 → 换元法/三角换元/代数换元
    DOMAIN_TRAP = "定义域陷阱形式变换"  # 定义域遗漏 → 分母/根号/对数
    CLASSIFICATION_DIM = "分类讨论维度增加"  # 分类讨论不全 → 单参数/双参数/分段
    COMPUTE_COMPLEXITY = "计算复杂度增加"  # 计算错误 → 整数/分数/带根号系数
    CONCEPT_ANGLE = "概念考察角度变换"  # 概念混淆 → 单调性/奇偶性/周期性
    METHOD_SWITCH = "最优解法变换"  # 方法选择不当 → 配方/判别式/图像

    @property
    def label(self) -> str:
        """返回人类可读的中文标签。"""
        return self.value


class VariantGrade(str, Enum):
    """变式题质量等级（依据与原题的相似度划分）。"""

    EXCELLENT = "优秀"  # 相似度 0.3-0.5：考点相同，形式差异大
    GOOD = "良好"  # 相似度 0.5-0.7：可以接受
    POOR = "差"  # 相似度 >0.7：换汤不换药，丢弃

    @property
    def acceptable(self) -> bool:
        """优秀与良好视为合格变式。"""
        return self in (VariantGrade.EXCELLENT, VariantGrade.GOOD)


@dataclass(slots=True)
class ErrorCause:
    """用户出错的核心易错逻辑点（变式生成的靶心）。

    Attributes:
        error_type: 错误类型中文名（对齐 apex-math ``ErrorType`` 的取值）。
        detail: 具体错在哪（自然语言描述）。
        variant_type: 推荐的靶向变式策略。
        knowledge_points: 涉及的知识点。
        confidence: 错因判定置信度 0-1。
    """

    error_type: str
    detail: str = ""
    variant_type: VariantType = VariantType.CONCEPT_ANGLE
    knowledge_points: list[str] = field(default_factory=list)
    confidence: float = 0.6


@dataclass(slots=True)
class VariantCandidate:
    """一道候选变式题。"""

    content: str
    answer: str = ""
    difficulty: float = 0.5
    trap: str = ""  # 埋设的易错点
    variant_type: VariantType = VariantType.CONCEPT_ANGLE
    knowledge_points: list[str] = field(default_factory=list)
    solution_method: str = ""  # 预期最优解法
    source: str = "ai"  # ai / local
    polished: bool = False  # 是否经过打磨官二次优化

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "answer": self.answer,
            "difficulty": self.difficulty,
            "trap": self.trap,
            "variant_type": self.variant_type.value,
            "knowledge_points": list(self.knowledge_points),
            "solution_method": self.solution_method,
            "source": self.source,
            "polished": self.polished,
        }


@dataclass(slots=True)
class SolveCheck:
    """SymPy 求解验证结果（三重审核的第二重）。

    Attributes:
        solvable: 题目是否有解（可解析、不自相矛盾）。
        answer_correct: 给定答案是否正确（``None`` 表示无法本地判定）。
        consistent: 条件是否自洽（无矛盾）。
        method: 使用的验证手段。
        detail: 验证细节说明。
    """

    solvable: bool
    answer_correct: bool | None = None
    consistent: bool = True
    method: str = "sympy"
    detail: str = ""

    @property
    def passed(self) -> bool:
        """通过标准：有解、自洽，且答案未被证伪。"""
        return self.solvable and self.consistent and self.answer_correct is not False


@dataclass(slots=True)
class VariantQuality:
    """变式题质量与差异化评估结果。"""

    is_good_variant: bool
    similarity_score: float  # 0-1，越低越好
    structural_same: bool
    difficulty_delta: float
    grade: VariantGrade
    improvement_suggestions: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.is_good_variant


@dataclass(slots=True)
class PipelineStats:
    """多智能体闭环各重通过率统计。"""

    generated: int = 0  # 第一重产出数
    solved: int = 0  # 通过求解验证数
    polished: int = 0  # 通过打磨数
    deduped: int = 0  # 去重后剩余
    accepted: int = 0  # 最终合格数
    rounds: int = 0  # 重生轮数

    @property
    def solve_pass_rate(self) -> float:
        """第一重→第二重通过率。"""
        return self.solved / self.generated if self.generated else 0.0

    @property
    def polish_pass_rate(self) -> float:
        """第二重→第三重通过率。"""
        return self.polished / self.solved if self.solved else 0.0

    @property
    def final_pass_rate(self) -> float:
        """最终成品合格率。"""
        return self.accepted / self.generated if self.generated else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated": self.generated,
            "solved": self.solved,
            "polished": self.polished,
            "deduped": self.deduped,
            "accepted": self.accepted,
            "rounds": self.rounds,
            "solve_pass_rate": round(self.solve_pass_rate, 3),
            "polish_pass_rate": round(self.polish_pass_rate, 3),
            "final_pass_rate": round(self.final_pass_rate, 3),
        }


@dataclass(slots=True)
class GenerationResult:
    """一次变式生成的完整结果。"""

    original_id: int | None
    error_cause: ErrorCause
    variants: list[VariantCandidate] = field(default_factory=list)  # 合格成品
    qualities: list[VariantQuality] = field(default_factory=list)  # 与 variants 对齐
    rejected: list[VariantCandidate] = field(default_factory=list)  # 被淘汰的候选
    stats: PipelineStats = field(default_factory=PipelineStats)
    persisted_ids: list[int] = field(default_factory=list)  # 入库后的题目 id

    @property
    def count(self) -> int:
        return len(self.variants)
