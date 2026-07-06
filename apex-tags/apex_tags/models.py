"""apex-tags 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class TagStats:
    """标签统计。"""

    tag_id: int
    name: str
    question_count: int
    correct_rate: float  # 该标签下题目的平均正确率 0-1
    avg_difficulty: float  # 平均难度 0-1


@dataclass(slots=True)
class SmartTagResult:
    """一个智能标签的动态计算结果。"""

    name: str
    description: str
    question_ids: list[int] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.question_ids)


@dataclass(slots=True)
class TagCloudEntry:
    """标签云的一项。"""

    tag_id: int
    name: str
    color: str
    count: int
