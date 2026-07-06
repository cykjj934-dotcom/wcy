"""apex-classifier 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ClassifyStatus(str, Enum):
    """分类状态（按置信度）。"""

    AUTO = "auto"  # ≥0.8 自动归类
    SUGGEST = "suggest"  # 0.5-0.8 建议分类
    PENDING = "pending"  # <0.5 待分类


class ClassifySource(str, Enum):
    """分类来源。"""

    LOCAL = "local"  # 本地规则
    AI = "ai"  # AI 校准
    USER = "user"  # 用户修正


# 置信度阈值。
AUTO_THRESHOLD = 0.8
SUGGEST_THRESHOLD = 0.5


def status_for(confidence: float) -> ClassifyStatus:
    """根据置信度返回分类状态。"""
    if confidence >= AUTO_THRESHOLD:
        return ClassifyStatus.AUTO
    if confidence >= SUGGEST_THRESHOLD:
        return ClassifyStatus.SUGGEST
    return ClassifyStatus.PENDING


@dataclass(slots=True)
class CategoryScore:
    """各维度打分明细。"""

    keyword: float = 0.0
    expression: float = 0.0
    qtype: float = 0.0
    complexity: float = 0.0
    total: float = 0.0


@dataclass(slots=True)
class ClassificationResult:
    """分类结果。"""

    category: str
    sub_category: str = ""
    confidence: float = 0.0
    status: ClassifyStatus = ClassifyStatus.PENDING
    source: ClassifySource = ClassifySource.LOCAL
    score: CategoryScore = field(default_factory=CategoryScore)
    difficulty: float = 0.5
    alternatives: list[tuple[str, float]] = field(default_factory=list)


@dataclass(slots=True)
class KnowledgePoint:
    """提取出的知识点。"""

    name: str
    importance: float = 0.5
    role: str = "核心考点"


@dataclass(slots=True)
class TagSuggestion:
    """自动生成的标签建议。"""

    name: str
    confidence: float
    kind: str  # knowledge / method / quality


@dataclass(slots=True)
class QualityAssessment:
    """题目质量评估。"""

    quality_score: float  # 0-1
    is_good: bool = False  # 好题
    is_classic: bool = False  # 经典题
    is_error_prone: bool = False  # 易错题
    is_mother: bool = False  # 母题
    is_trap: bool = False  # 陷阱题
    reasons: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AutoClassifyResult:
    """一道题的完整自动归类结果。"""

    classification: ClassificationResult
    knowledge_points: list[KnowledgePoint] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    tags: list[TagSuggestion] = field(default_factory=list)
    quality: QualityAssessment | None = None
