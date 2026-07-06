"""双向链接（links）CRUD —— 知识网络的核心。

链接在语义上是双向的：A→B 的「同考点」关联意味着 B 也与 A 同考点。
因此 :func:`neighbors` 会同时从 ``from`` 和 ``to`` 两个方向检索邻居。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..database import Database
from ..exceptions import DatabaseError
from ..models import Link
from . import _engine as E

_TABLE = "links"


@dataclass(slots=True)
class Neighbor:
    """一个邻居题目及其与源题的链接信息。"""

    question_id: int
    link_type: str
    strength: float
    description: str
    direction: str  # outgoing（本题指向它）/ incoming（它指向本题）


def create(
    db: Database,
    from_question_id: int,
    to_question_id: int,
    link_type: str,
    *,
    strength: float = 0.5,
    description: str = "",
    is_auto: bool = False,
) -> int:
    """创建一条链接，返回新 id。

    Raises:
        DatabaseError: 自己链到自己。
    """
    if from_question_id == to_question_id:
        raise DatabaseError(
            "不能把题目链接到自身。修复建议：检查 from/to 是否传反或相同。"
        )
    link = Link(
        from_question_id=from_question_id,
        to_question_id=to_question_id,
        link_type=link_type,
        strength=strength,
        description=description,
        is_auto=is_auto,
        created_at=E.now_iso(),
    )
    return E.insert(db, _TABLE, link)


def get(db: Database, link_id: int) -> Link | None:
    """按 id 获取链接。"""
    return E.get_by_id(db, _TABLE, Link, link_id)


def delete(db: Database, link_id: int) -> bool:
    """删除链接。"""
    return E.delete_by_id(db, _TABLE, link_id)


def update(db: Database, link_id: int, **changes: object) -> bool:
    """更新链接字段（强度、描述等）。"""
    return E.update_fields(db, _TABLE, link_id, dict(changes))


def neighbors(
    db: Database, question_id: int, *, link_type: str | None = None
) -> list[Neighbor]:
    """返回某题的所有邻居（双向），可按链接类型过滤。"""
    type_clause = " AND link_type = ?" if link_type else ""
    params_out: tuple[object, ...] = (
        (question_id, link_type) if link_type else (question_id,)
    )
    outgoing = db.query_all(
        f"SELECT to_question_id AS qid, link_type, strength, description "
        f"FROM links WHERE from_question_id = ?{type_clause}",
        params_out,
    )
    incoming = db.query_all(
        f"SELECT from_question_id AS qid, link_type, strength, description "
        f"FROM links WHERE to_question_id = ?{type_clause}",
        params_out,
    )
    result = [
        Neighbor(
            question_id=int(r["qid"]), link_type=r["link_type"],
            strength=float(r["strength"]), description=r["description"],
            direction="outgoing",
        )
        for r in outgoing
    ]
    result += [
        Neighbor(
            question_id=int(r["qid"]), link_type=r["link_type"],
            strength=float(r["strength"]), description=r["description"],
            direction="incoming",
        )
        for r in incoming
    ]
    return result


def list_by_type(db: Database, link_type: str, *, limit: int | None = None) -> list[Link]:
    """按链接类型列出全部链接。"""
    return E.list_rows(
        db, _TABLE, Link, where="link_type = ?", params=(link_type,),
        order_by="strength DESC", limit=limit,
    )


def degree(db: Database, question_id: int) -> int:
    """返回某题的连接度（出度 + 入度），用于评估知识网络中心性。"""
    return E.count(
        db, _TABLE, where="from_question_id = ? OR to_question_id = ?",
        params=(question_id, question_id),
    )


def exists(db: Database, from_question_id: int, to_question_id: int, link_type: str) -> bool:
    """判断某条链接是否已存在。"""
    return (
        E.count(
            db, _TABLE,
            where="from_question_id = ? AND to_question_id = ? AND link_type = ?",
            params=(from_question_id, to_question_id, link_type),
        )
        > 0
    )
