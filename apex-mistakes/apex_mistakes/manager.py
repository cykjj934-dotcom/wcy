"""错题本管理：列表、筛选、标注、移除/恢复。"""

from __future__ import annotations

from dataclasses import dataclass

from apex_db import Database

from . import collector
from .collector import MistakeStore
from .exceptions import MistakeNotFoundError
from .mastery import consecutive_correct, question_mastery
from .models import MasteryLevel, MistakeEntry, MistakeType, Severity


@dataclass(slots=True)
class MistakeFilter:
    """错题本筛选条件。"""

    error_type: MistakeType | None = None
    severity: Severity | None = None
    min_wrong_count: int | None = None
    mastery: MasteryLevel | None = None
    high_frequency_only: bool = False


class MistakeBook:
    """错题本。"""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._store = MistakeStore(db)

    def build_entry(self, question_id: int) -> MistakeEntry:
        """构建某题的错题记录（聚合次数/掌握/严重度/类型/备注）。

        Raises:
            MistakeNotFoundError: 该题没有错误记录。
        """
        wc = collector.wrong_count(self._db, question_id)
        if wc == 0:
            raise MistakeNotFoundError(f"题目 {question_id} 没有错误记录。")
        return MistakeEntry(
            question_id=question_id,
            wrong_count=wc,
            consecutive_correct=consecutive_correct(self._db, question_id),
            last_wrong_at=collector.last_wrong_at(self._db, question_id),
            mastery=question_mastery(self._db, question_id),
            severity=collector.compute_severity(self._db, question_id),
            error_types=collector.error_types(self._db, question_id),
            note=self._store.get_note(question_id),
            is_high_frequency=collector.is_high_frequency(self._db, question_id),
        )

    def get_mistakes(
        self, *, filter: MistakeFilter | None = None, page: int = 1, page_size: int = 20
    ) -> list[MistakeEntry]:
        """获取错题列表（分页，按错误次数降序），可筛选。

        Args:
            filter: 筛选条件。
            page: 页码。
            page_size: 每页数量。

        Returns:
            :class:`MistakeEntry` 列表。
        """
        entries = [self.build_entry(qid) for qid in collector.mistake_question_ids(self._db)]
        if filter:
            entries = [e for e in entries if self._match(e, filter)]
        entries.sort(key=lambda e: e.wrong_count, reverse=True)
        start = (max(1, page) - 1) * page_size
        return entries[start : start + page_size]

    @staticmethod
    def _match(entry: MistakeEntry, flt: MistakeFilter) -> bool:
        if flt.error_type and flt.error_type not in entry.error_types:
            return False
        if flt.severity and entry.severity is not flt.severity:
            return False
        if flt.min_wrong_count is not None and entry.wrong_count < flt.min_wrong_count:
            return False
        if flt.mastery and entry.mastery is not flt.mastery:
            return False
        if flt.high_frequency_only and not entry.is_high_frequency:
            return False
        return True

    def count(self) -> int:
        """错题本题目数。"""
        return len(collector.mistake_question_ids(self._db))

    # ---- 标注 ----

    def mark_error_type(self, question_id: int, mistake_type: MistakeType) -> None:
        """人工标记错误类型（覆盖自动识别）。"""
        self._store.set_type_override(question_id, mistake_type)

    def set_severity(self, question_id: int, severity: Severity) -> None:
        """人工设置严重程度。"""
        self._store.set_severity_override(question_id, severity)

    def add_note(self, question_id: int, note: str) -> None:
        """为错题添加备注（错在哪、为什么错）。"""
        self._store.set_note(question_id, note)

    def get_note(self, question_id: int) -> str:
        """获取错题备注。"""
        return self._store.get_note(question_id)

    # ---- 移除 / 恢复 ----

    def remove(self, question_id: int) -> None:
        """从错题本移除（掌握了）。"""
        self._store.add_removed(question_id)

    def restore(self, question_id: int) -> bool:
        """恢复被移除的错题。"""
        return self._store.restore(question_id)

    def auto_remove_mastered(self) -> list[int]:
        """自动移除已完全掌握的错题，返回被移除的 id 列表。"""
        removed: list[int] = []
        for qid in collector.mistake_question_ids(self._db):
            if question_mastery(self._db, qid) is MasteryLevel.FULL:
                self.remove(qid)
                removed.append(qid)
        return removed
