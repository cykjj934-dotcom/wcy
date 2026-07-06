"""apex-library 业务模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from apex_db.models import (
    Attempt,
    KnowledgeTag,
    MemoryState,
    Question,
    Solution,
    Tag,
)


class SortBy(str, Enum):
    """排序字段。"""

    CREATED = "created_at"
    DIFFICULTY = "difficulty"
    QUALITY = "quality_score"
    ACCURACY = "accuracy"
    NEXT_REVIEW = "next_review"


@dataclass(slots=True)
class SearchFilter:
    """题库筛选条件。"""

    category: str | None = None
    sub_category: str | None = None
    min_difficulty: float | None = None
    max_difficulty: float | None = None
    tag_ids: list[int] = field(default_factory=list)
    tag_mode: str = "AND"  # AND / OR
    knowledge_id: int | None = None
    source: str | None = None
    min_quality: float | None = None
    is_premium: bool | None = None
    is_classic: bool | None = None
    is_mother: bool | None = None
    created_after: str | None = None
    created_before: str | None = None


@dataclass(slots=True)
class SearchResult:
    """分页搜索结果。"""

    questions: list[Question]
    total: int  # 满足条件的总数
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages


@dataclass(slots=True)
class QuestionDetail:
    """题目完整详情（聚合所有关联信息）。"""

    question: Question
    solutions: list[Solution] = field(default_factory=list)
    knowledge_points: list[KnowledgeTag] = field(default_factory=list)
    tags: list[Tag] = field(default_factory=list)
    links: list[Any] = field(default_factory=list)  # LinkView
    memory_state: MemoryState | None = None
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        if not self.attempts:
            return 0.0
        correct = sum(1 for a in self.attempts if a.is_correct)
        return round(correct / len(self.attempts), 4)


@dataclass(slots=True)
class BatchResult:
    """批量操作结果。"""

    succeeded: list[int] = field(default_factory=list)
    failed: list[tuple[int, str]] = field(default_factory=list)  # (索引或id, 原因)

    @property
    def success_count(self) -> int:
        return len(self.succeeded)

    @property
    def fail_count(self) -> int:
        return len(self.failed)


@dataclass(slots=True)
class LibraryStats:
    """题库整体统计。"""

    total: int
    by_category: dict[str, int]
    difficulty_distribution: dict[str, int]  # 简单/中等/困难/压轴
    avg_accuracy: float
    today_added: int
    week_added: int
    month_added: int
    premium_count: int
    mistake_count: int
    knowledge_coverage: int  # 已被题目覆盖的知识点数


@dataclass(slots=True)
class DuplicateMatch:
    """重复检测命中项。"""

    question: Question
    similarity: float  # 0-1
    reason: str  # text / math
