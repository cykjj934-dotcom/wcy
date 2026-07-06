"""解法（solutions）CRUD，支持一题多解。"""

from __future__ import annotations

from ..database import Database
from ..models import Solution
from . import _engine as E

_TABLE = "solutions"


def create(db: Database, solution: Solution) -> int:
    """为题目新增一种解法，返回新 id。"""
    return E.insert(db, _TABLE, solution)


def get(db: Database, solution_id: int) -> Solution | None:
    """按 id 获取解法。"""
    return E.get_by_id(db, _TABLE, Solution, solution_id)


def update(db: Database, solution_id: int, **changes: object) -> bool:
    """更新解法字段。"""
    return E.update_fields(db, _TABLE, solution_id, dict(changes))


def delete(db: Database, solution_id: int) -> bool:
    """删除解法。"""
    return E.delete_by_id(db, _TABLE, solution_id)


def list_for_question(db: Database, question_id: int) -> list[Solution]:
    """列出某题的全部解法，按推荐顺序（order_index）排列。"""
    return E.list_rows(
        db, _TABLE, Solution, where="question_id = ?", params=(question_id,),
        order_by="order_index ASC, id ASC",
    )


def get_optimal(db: Database, question_id: int) -> Solution | None:
    """获取某题的最优解（若标记了多个，取 order_index 最小者）。"""
    rows = E.list_rows(
        db, _TABLE, Solution, where="question_id = ? AND is_optimal = 1",
        params=(question_id,), order_by="order_index ASC", limit=1,
    )
    return rows[0] if rows else None


def set_optimal(db: Database, solution_id: int) -> bool:
    """把某解法设为该题唯一最优解（先清除同题其他最优标记）。"""
    sol = E.require_by_id(db, _TABLE, Solution, solution_id)
    with db.transaction() as conn:
        conn.execute(
            "UPDATE solutions SET is_optimal = 0 WHERE question_id = ?",
            (sol.question_id,),
        )
        cur = conn.execute(
            "UPDATE solutions SET is_optimal = 1 WHERE id = ?", (solution_id,)
        )
        return cur.rowcount > 0
