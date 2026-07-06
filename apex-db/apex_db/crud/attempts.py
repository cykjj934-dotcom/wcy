"""作答记录（attempts）CRUD。"""

from __future__ import annotations

from ..database import Database
from ..models import Attempt
from . import _engine as E

_TABLE = "attempts"


def create(db: Database, attempt: Attempt) -> int:
    """记录一次作答，自动填充创建时间，返回新 id。"""
    attempt.created_at = attempt.created_at or E.now_iso()
    return E.insert(db, _TABLE, attempt)


def get(db: Database, attempt_id: int) -> Attempt | None:
    """按 id 获取作答记录。"""
    return E.get_by_id(db, _TABLE, Attempt, attempt_id)


def delete(db: Database, attempt_id: int) -> bool:
    """删除作答记录。"""
    return E.delete_by_id(db, _TABLE, attempt_id)


def list_for_question(db: Database, question_id: int, *, limit: int | None = None) -> list[Attempt]:
    """列出某题的作答历史（按时间倒序）。"""
    return E.list_rows(
        db, _TABLE, Attempt, where="question_id = ?", params=(question_id,),
        order_by="created_at DESC", limit=limit,
    )


def recent(db: Database, *, limit: int = 20) -> list[Attempt]:
    """最近的作答记录。"""
    return E.list_rows(db, _TABLE, Attempt, order_by="created_at DESC", limit=limit)


def accuracy_for_question(db: Database, question_id: int) -> float:
    """某题的历史正确率（无记录返回 0.0）。"""
    total = E.count(db, _TABLE, where="question_id = ?", params=(question_id,))
    if total == 0:
        return 0.0
    correct = E.count(
        db, _TABLE, where="question_id = ? AND is_correct = 1", params=(question_id,)
    )
    return round(correct / total, 4)


def mistake_distribution(db: Database) -> dict[str, int]:
    """统计各类错误类型的数量，用于薄弱点分析。"""
    rows = db.query_all(
        "SELECT mistake_type, COUNT(*) AS n FROM attempts "
        "WHERE mistake_type IS NOT NULL GROUP BY mistake_type"
    )
    return {r["mistake_type"]: int(r["n"]) for r in rows}
