"""apex-parser 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class QuestionType(str, Enum):
    """题目类型。"""

    CHOICE = "选择题"
    FILL = "填空题"
    SOLVE = "解答题"
    PROOF = "证明题"
    UNKNOWN = "未知"


class ParseSource(str, Enum):
    """解析来源。"""

    AI = "ai"
    LOCAL = "local"  # 本地兜底，标记待人工确认


@dataclass(slots=True)
class KnowledgeDict:
    """提取出的知识点。"""

    name: str
    importance: float = 0.5  # 0-1
    role: str = "核心考点"  # 核心考点/次要考点/工具性知识点/陷阱点


@dataclass(slots=True)
class StepDict:
    """解答的一个步骤。"""

    index: int
    content: str
    is_key: bool = False  # 是否关键步骤（核心突破点）
    method: str = ""  # 使用的方法
    verified: bool | None = None  # 本地数学校验结果（None 表示未校验）


@dataclass(slots=True)
class QuestionDict:
    """结构化的题目数据。"""

    content: str  # 题干（标准化）
    conditions: list[str] = field(default_factory=list)  # 已知条件
    goal: str = ""  # 求解目标
    answer: str = ""  # 答案
    category: str = ""  # 一级分类
    sub_category: str = ""  # 二级分类
    difficulty: float = 0.5
    question_type: QuestionType = QuestionType.UNKNOWN
    knowledge_points: list[KnowledgeDict] = field(default_factory=list)
    confidence: float = 0.0  # 解析置信度 0-1
    source: ParseSource = ParseSource.AI
    needs_review: bool = False  # 是否待人工确认
    issues: list[str] = field(default_factory=list)  # 校验发现的问题

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "conditions": self.conditions,
            "goal": self.goal,
            "answer": self.answer,
            "category": self.category,
            "sub_category": self.sub_category,
            "difficulty": self.difficulty,
            "question_type": self.question_type.value,
            "knowledge_points": [
                {"name": k.name, "importance": k.importance, "role": k.role}
                for k in self.knowledge_points
            ],
            "confidence": self.confidence,
            "source": self.source.value,
            "needs_review": self.needs_review,
            "issues": self.issues,
        }


@dataclass(slots=True)
class BatchItemResult:
    """批量解析中单条结果。"""

    index: int
    raw_text: str
    question: QuestionDict | None
    ok: bool
    error: str = ""
    duplicate_of: int | None = None  # 若为重复，指向首次出现的索引


@dataclass(slots=True)
class BatchResult:
    """批量解析整体结果。"""

    items: list[BatchItemResult]

    @property
    def success_count(self) -> int:
        return sum(1 for i in self.items if i.ok)

    @property
    def fail_count(self) -> int:
        return sum(1 for i in self.items if not i.ok and i.duplicate_of is None)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for i in self.items if i.duplicate_of is not None)

    @property
    def questions(self) -> list[QuestionDict]:
        return [i.question for i in self.items if i.question is not None]
