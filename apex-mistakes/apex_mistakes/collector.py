"""错题自动归集与错误类型识别。

错题本是 attempts 表中「做错过的题」的派生视图；可变元数据（移除、备注、
类型/严重度人工覆盖）存于 system_config，不改 schema。
"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import reviews as reviews_crud

from .models import MistakeType, Severity

# 高频错题阈值（错误次数 ≥ 此值）。
HIGH_FREQUENCY_THRESHOLD = 3

_REMOVED_KEY = "mistakes:removed"


class MistakeStore:
    """错题本可变元数据存储（基于 system_config）。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    def removed_ids(self) -> set[int]:
        raw = reviews_crud.get_config(self._db, _REMOVED_KEY, "[]")
        try:
            return {int(x) for x in json.loads(raw)}
        except (json.JSONDecodeError, TypeError, ValueError):
            return set()

    def set_removed(self, ids: set[int]) -> None:
        reviews_crud.set_config(self._db, _REMOVED_KEY, json.dumps(sorted(ids)))

    def add_removed(self, qid: int) -> None:
        ids = self.removed_ids()
        ids.add(qid)
        self.set_removed(ids)

    def restore(self, qid: int) -> bool:
        ids = self.removed_ids()
        if qid in ids:
            ids.discard(qid)
            self.set_removed(ids)
            return True
        return False

    def get_note(self, qid: int) -> str:
        return reviews_crud.get_config(self._db, f"mistakes:note:{qid}", "") or ""

    def set_note(self, qid: int, note: str) -> None:
        reviews_crud.set_config(self._db, f"mistakes:note:{qid}", note)

    def get_type_override(self, qid: int) -> MistakeType | None:
        v = reviews_crud.get_config(self._db, f"mistakes:type:{qid}", "")
        return MistakeType(v) if v else None

    def set_type_override(self, qid: int, mtype: MistakeType) -> None:
        reviews_crud.set_config(self._db, f"mistakes:type:{qid}", mtype.value)

    def get_severity_override(self, qid: int) -> Severity | None:
        v = reviews_crud.get_config(self._db, f"mistakes:severity:{qid}", "")
        return Severity(v) if v else None

    def set_severity_override(self, qid: int, severity: Severity) -> None:
        reviews_crud.set_config(self._db, f"mistakes:severity:{qid}", severity.value)


def mistake_question_ids(db: Database, *, include_removed: bool = False) -> list[int]:
    """返回错题本中的题目 id（做错过且未移除）。"""
    rows = db.query_all(
        "SELECT DISTINCT question_id FROM attempts WHERE is_correct = 0 ORDER BY question_id"
    )
    ids = [int(r["question_id"]) for r in rows]
    if include_removed:
        return ids
    removed = MistakeStore(db).removed_ids()
    return [i for i in ids if i not in removed]


def wrong_count(db: Database, question_id: int) -> int:
    """某题累计做错次数。"""
    row = db.query_one(
        "SELECT COUNT(*) AS n FROM attempts WHERE question_id = ? AND is_correct = 0",
        (question_id,),
    )
    return int(row["n"]) if row else 0


def last_wrong_at(db: Database, question_id: int) -> str | None:
    """某题最近一次做错的时间。"""
    row = db.query_one(
        "SELECT MAX(created_at) AS t FROM attempts "
        "WHERE question_id = ? AND is_correct = 0",
        (question_id,),
    )
    return row["t"] if row and row["t"] else None


def error_types(db: Database, question_id: int) -> list[MistakeType]:
    """识别某题的错误类型集合（人工覆盖优先，否则取作答记录中的类型）。"""
    store = MistakeStore(db)
    override = store.get_type_override(question_id)
    if override is not None:
        return [override]
    rows = db.query_all(
        "SELECT DISTINCT mistake_type FROM attempts "
        "WHERE question_id = ? AND is_correct = 0 AND mistake_type IS NOT NULL",
        (question_id,),
    )
    types = [MistakeType.from_db(r["mistake_type"]) for r in rows]
    seen: list[MistakeType] = []
    for t in types:
        if t is not MistakeType.UNKNOWN and t not in seen:
            seen.append(t)
    return seen or [MistakeType.UNKNOWN]


def is_high_frequency(
    db: Database, question_id: int, *, threshold: int = HIGH_FREQUENCY_THRESHOLD
) -> bool:
    """是否为高频错题。"""
    return wrong_count(db, question_id) >= threshold


def compute_severity(db: Database, question_id: int) -> Severity:
    """依据错误次数推断严重程度（人工覆盖优先）。"""
    override = MistakeStore(db).get_severity_override(question_id)
    if override is not None:
        return override
    n = wrong_count(db, question_id)
    if n >= 5:
        return Severity.SEVERE
    if n >= 3:
        return Severity.IMPORTANT
    return Severity.NORMAL
