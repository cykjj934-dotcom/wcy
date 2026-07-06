"""apex-mindmap 数据模型与枚举。"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MindmapKind(str, Enum):
    """思维导图类型。"""

    FULL = "full"  # 全库
    CATEGORY = "category"  # 分类
    MONTHLY = "monthly"  # 月度
    MISTAKE = "mistake"  # 错题


def mastery_emoji(mastery: float | None) -> str:
    """掌握度 → 颜色 emoji（🟢精通/🟡一般/🔴薄弱/⚪未知）。"""
    if mastery is None:
        return "⚪"
    if mastery >= 0.80:
        return "🟢"
    if mastery >= 0.60:
        return "🟡"
    return "🔴"


@dataclass(slots=True)
class MindNode:
    """思维导图节点。"""

    label: str
    children: list["MindNode"] = field(default_factory=list)
    mastery: float | None = None  # 0-1
    color: str = ""  # 掌握度配色（hex），由构建器填充
    question_count: int = 0
    accuracy: float | None = None  # 0-1
    question_id: int | None = None  # 题目叶子节点对应的题目 id
    knowledge_id: int | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def add_child(self, child: "MindNode") -> "MindNode":
        """添加子节点并返回它（便于链式构建）。"""
        self.children.append(child)
        return child

    def walk(self) -> Iterator["MindNode"]:
        """先序遍历自身与所有后代。"""
        yield self
        for child in self.children:
            yield from child.walk()

    @property
    def is_leaf(self) -> bool:
        return not self.children

    @property
    def display_label(self) -> str:
        """带掌握度 emoji 与计数的展示标签。"""
        parts = [mastery_emoji(self.mastery), self.label] if self.mastery is not None else [self.label]
        suffix = []
        if self.question_count:
            suffix.append(f"{self.question_count}题")
        if self.accuracy is not None:
            suffix.append(f"{self.accuracy:.0%}")
        text = " ".join(parts)
        return f"{text}（{' · '.join(suffix)}）" if suffix else text

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "mastery": self.mastery,
            "question_count": self.question_count,
            "accuracy": self.accuracy,
            "question_id": self.question_id,
            "knowledge_id": self.knowledge_id,
            "children": [c.to_dict() for c in self.children],
        }


@dataclass(slots=True)
class Mindmap:
    """一张思维导图。"""

    root: MindNode
    title: str
    kind: MindmapKind

    def node_count(self) -> int:
        """节点总数。"""
        return sum(1 for _ in self.root.walk())

    def walk(self) -> Iterator[MindNode]:
        """遍历全部节点。"""
        return self.root.walk()

    @property
    def is_empty(self) -> bool:
        """仅有根节点且无子节点视为空。"""
        return not self.root.children
