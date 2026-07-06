"""apex-io 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from apex_db.models import Question


class ExportFormat(str, Enum):
    """导出格式。"""

    APEX = "apex"  # 原生完整格式（.apex）
    JSON = "json"
    MARKDOWN = "markdown"
    EXCEL = "excel"  # .xlsx（需 openpyxl）
    CSV = "csv"
    ANKI = "anki"  # Anki 可导入的 TSV
    QUIZLET = "quizlet"  # Quizlet 闪卡 TSV


class ImportFormat(str, Enum):
    """导入格式。"""

    APEX = "apex"
    JSON = "json"
    MARKDOWN = "markdown"
    WORD = "word"  # .docx
    TEXT = "text"
    CSV = "csv"


class ConflictStrategy(str, Enum):
    """导入冲突处理策略。"""

    SKIP = "skip"  # 跳过（保留已有）
    OVERWRITE = "overwrite"  # 覆盖（替换已有）
    MERGE = "merge"  # 合并（保留两者）
    RENAME = "rename"  # 重命名（加后缀）


@dataclass(slots=True)
class ExportScope:
    """导出范围筛选。"""

    all: bool = True
    category: str | None = None
    tag_id: int | None = None
    min_difficulty: float | None = None
    max_difficulty: float | None = None
    premium_only: bool = False
    mistakes_only: bool = False
    question_ids: list[int] | None = None  # 显式指定

    def is_filtered(self) -> bool:
        """是否设置了任何筛选条件。"""
        return not self.all or any(
            v is not None for v in (self.category, self.tag_id, self.min_difficulty,
                                    self.max_difficulty, self.question_ids)
        ) or self.premium_only or self.mistakes_only


@dataclass(slots=True)
class ExportContent:
    """导出内容选择（题面始终包含）。"""

    answer: bool = True
    solutions: bool = True
    knowledge: bool = True
    tags: bool = True
    memory_state: bool = False
    attempts: bool = False

    @classmethod
    def full(cls) -> "ExportContent":
        """包含全部内容（用于完整备份）。"""
        return cls(answer=True, solutions=True, knowledge=True, tags=True,
                   memory_state=True, attempts=True)

    @classmethod
    def minimal(cls) -> "ExportContent":
        """仅题面与答案。"""
        return cls(answer=True, solutions=False, knowledge=False, tags=False,
                   memory_state=False, attempts=False)


@dataclass(slots=True)
class ExportResult:
    """导出结果。"""

    format: ExportFormat
    path: str
    question_count: int
    size_bytes: int = 0
    encrypted: bool = False


@dataclass(slots=True)
class ImportPreviewItem:
    """导入预览中的一条。"""

    content: str
    category: str = ""
    answer: str = ""
    is_conflict: bool = False
    existing_id: int | None = None


@dataclass(slots=True)
class ImportPreview:
    """导入预览。"""

    format: ImportFormat
    items: list[ImportPreviewItem] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def conflict_count(self) -> int:
        return sum(1 for i in self.items if i.is_conflict)

    @property
    def new_count(self) -> int:
        return self.total - self.conflict_count


@dataclass(slots=True)
class ImportResult:
    """导入结果。"""

    imported_ids: list[int] = field(default_factory=list)
    skipped: int = 0
    overwritten: int = 0
    merged: int = 0
    renamed: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def total_processed(self) -> int:
        return len(self.imported_ids) + self.skipped + self.overwritten + self.merged + self.renamed

    def to_dict(self) -> dict[str, Any]:
        return {
            "imported": len(self.imported_ids),
            "skipped": self.skipped,
            "overwritten": self.overwritten,
            "merged": self.merged,
            "renamed": self.renamed,
            "errors": list(self.errors),
        }


def question_to_card(q: Question, *, with_answer: bool = True) -> tuple[str, str]:
    """把题目转成 (正面, 背面) 闪卡对（Anki/Quizlet 用）。"""
    front = q.content
    back = q.answer if with_answer else ""
    return front, back
