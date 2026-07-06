"""CRUD 通用引擎（内部工具，减少各实体的样板代码）。"""

from __future__ import annotations

import re
from dataclasses import asdict, fields, is_dataclass
from datetime import datetime
from typing import Any, TypeVar

from ..database import Database
from ..exceptions import RecordNotFoundError
from ..models import from_row

T = TypeVar("T")

# 表名/列名安全校验：仅允许字母、数字、下划线
_IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _validate_identifier(name: str, kind: str = "标识符") -> None:
    """校验 SQL 标识符仅含安全字符，拒绝注入攻击。"""
    if not _IDENTIFIER_PATTERN.match(name):
        raise ValueError(
            f"非法{kind} {name!r}：仅允许字母、数字、下划线，且不能以数字开头。"
        )


def now_iso() -> str:
    """当前时间的 ISO 字符串（统一时间格式）。"""
    return datetime.now().isoformat(timespec="seconds")


def _to_db_value(value: Any) -> Any:
    """把 Python 值转换为可入库的值（bool -> 0/1）。"""
    if isinstance(value, bool):
        return int(value)
    return value


def _row_data(model: Any, *, exclude: set[str]) -> dict[str, Any]:
    data = asdict(model)
    return {k: _to_db_value(v) for k, v in data.items() if k not in exclude}


def insert(db: Database, table: str, model: Any, *, exclude: set[str] | None = None) -> int:
    """插入一行并返回新主键 id（在事务内执行）。

    Args:
        db: 数据库。
        table: 表名。
        model: dataclass 实例。
        exclude: 不写入的字段（默认排除 id）。

    Returns:
        新插入记录的自增 id。
    """
    exclude = exclude or {"id"}
    _validate_identifier(table, "表名")
    data = _row_data(model, exclude=exclude)
    columns = ", ".join(f"`{k}`" for k in data)
    placeholders = ", ".join("?" for _ in data)
    sql = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"
    with db.transaction() as conn:
        cur = conn.execute(sql, tuple(data.values()))
        return int(cur.lastrowid)


def get_by_id(db: Database, table: str, model_cls: type[T], row_id: int) -> T | None:
    """按主键查询并转换为 dataclass，查不到返回 None。"""
    _validate_identifier(table, "表名")
    row = db.query_one(f"SELECT * FROM {table} WHERE id = ?", (row_id,))
    return from_row(model_cls, row)


def require_by_id(db: Database, table: str, model_cls: type[T], row_id: int) -> T:
    """按主键查询，查不到抛 :class:`RecordNotFoundError`。"""
    result = get_by_id(db, table, model_cls, row_id)
    if result is None:
        raise RecordNotFoundError(
            f"{table} 中找不到 id={row_id} 的记录。修复建议：确认 id 是否存在。"
        )
    return result


def update_fields(db: Database, table: str, row_id: int, changes: dict[str, Any]) -> bool:
    """更新指定字段，返回是否有行被修改（在事务内执行）。"""
    if not changes:
        return False
    _validate_identifier(table, "表名")
    payload = {k: _to_db_value(v) for k, v in changes.items()}
    assignments = ", ".join(f"`{k}` = ?" for k in payload)
    sql = f"UPDATE {table} SET {assignments} WHERE id = ?"
    with db.transaction() as conn:
        cur = conn.execute(sql, (*payload.values(), row_id))
        return cur.rowcount > 0


def delete_by_id(db: Database, table: str, row_id: int) -> bool:
    """按主键删除，返回是否删除成功（在事务内执行）。"""
    _validate_identifier(table, "表名")
    with db.transaction() as conn:
        cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
        return cur.rowcount > 0


def count(db: Database, table: str, where: str = "", params: tuple[Any, ...] = ()) -> int:
    """统计行数，可带 where 条件。"""
    _validate_identifier(table, "表名")
    sql = f"SELECT COUNT(*) AS n FROM {table}"
    if where:
        sql += f" WHERE {where}"
    row = db.query_one(sql, params)
    return int(row["n"]) if row else 0


def list_rows(
    db: Database,
    table: str,
    model_cls: type[T],
    *,
    where: str = "",
    params: tuple[Any, ...] = (),
    order_by: str = "id DESC",
    limit: int | None = None,
    offset: int = 0,
) -> list[T]:
    """通用列表查询，返回 dataclass 列表。"""
    _validate_identifier(table, "表名")
    sql = f"SELECT * FROM {table}"
    if where:
        sql += f" WHERE {where}"
    if order_by:
        sql += f" ORDER BY {order_by}"
    if limit is not None:
        sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
    rows = db.query_all(sql, params)
    return [r for r in (from_row(model_cls, row) for row in rows) if r is not None]


def _assert_dataclass(model: Any) -> None:
    if not is_dataclass(model):
        raise TypeError(f"期望 dataclass，得到 {type(model)!r}")


def field_names(model_cls: type) -> list[str]:
    """返回 dataclass 的字段名列表。"""
    return [f.name for f in fields(model_cls)]
