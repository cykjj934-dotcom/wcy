"""FSRS 记忆状态（memory_states）CRUD。

每道题至多一条记忆状态（question_id UNIQUE）。本模块只负责存取，不实现
FSRS 调度算法本身（由后续记忆调度模块计算 stability/difficulty 后写入）。
"""

from __future__ import annotations

from ..database import Database
from ..models import MemoryState
from . import _engine as E

_TABLE = "memory_states"


def upsert(db: Database, state: MemoryState) -> int:
    """插入或更新某题的记忆状态，返回记录 id。

    依据 ``question_id`` 唯一约束做 upsert：已存在则更新可变字段。
    """
    existing = get_for_question(db, state.question_id)
    if existing is None:
        return E.insert(db, _TABLE, state)
    update(
        db,
        existing.id,  # type: ignore[arg-type]
        stability=state.stability,
        difficulty=state.difficulty,
        retrievability=state.retrievability,
        repetitions=state.repetitions,
        lapses=state.lapses,
        last_review=state.last_review,
        next_review=state.next_review,
        is_due=state.is_due,
    )
    return int(existing.id)  # type: ignore[arg-type]


def get(db: Database, state_id: int) -> MemoryState | None:
    """按 id 获取记忆状态。"""
    return E.get_by_id(db, _TABLE, MemoryState, state_id)


def get_for_question(db: Database, question_id: int) -> MemoryState | None:
    """获取某题的记忆状态。"""
    rows = E.list_rows(
        db, _TABLE, MemoryState, where="question_id = ?", params=(question_id,), limit=1
    )
    return rows[0] if rows else None


def update(db: Database, state_id: int, **changes: object) -> bool:
    """更新记忆状态字段。"""
    return E.update_fields(db, _TABLE, state_id, dict(changes))


def delete(db: Database, state_id: int) -> bool:
    """删除记忆状态。"""
    return E.delete_by_id(db, _TABLE, state_id)


def due_questions(db: Database, *, now_iso: str | None = None, limit: int | None = None) -> list[MemoryState]:
    """返回到期需要复习的题目记忆状态。

    判定条件：``is_due = 1`` 或 ``next_review <= now``。

    Args:
        now_iso: 当前时间 ISO 字符串，缺省取系统当前时间。
        limit: 最多返回条数。
    """
    now = now_iso or E.now_iso()
    return E.list_rows(
        db, _TABLE, MemoryState,
        where="is_due = 1 OR (next_review IS NOT NULL AND next_review <= ?)",
        params=(now,), order_by="next_review ASC", limit=limit,
    )


def count_due(db: Database, *, now_iso: str | None = None) -> int:
    """到期题目数量（用于首页提醒）。"""
    now = now_iso or E.now_iso()
    return E.count(
        db, _TABLE,
        where="is_due = 1 OR (next_review IS NOT NULL AND next_review <= ?)",
        params=(now,),
    )
