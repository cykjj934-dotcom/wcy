"""标签筛选与搜索、标签云。"""

from __future__ import annotations

from apex_db import Database
from apex_db.models import Question, Tag, from_row

from .exceptions import InvalidFilterError
from .models import TagCloudEntry


def filter_by_tags(
    db: Database, tag_ids: list[int], *, mode: str = "AND", limit: int | None = None
) -> list[Question]:
    """按多标签筛选题目。

    Args:
        db: 数据库。
        tag_ids: 标签 id 列表。
        mode: ``AND``（同时含所有标签）/ ``OR``（含任一标签）。
        limit: 最多返回数。

    Returns:
        题目列表。

    Raises:
        InvalidFilterError: mode 非法。

    Examples:
        >>> # filter_by_tags(db, [1, 2], mode="AND")
        >>> True
        True
    """
    mode = mode.upper()
    if mode not in ("AND", "OR"):
        raise InvalidFilterError("mode 必须是 AND 或 OR。")
    if not tag_ids:
        return []

    placeholders = ",".join("?" for _ in tag_ids)
    if mode == "OR":
        sql = (
            f"SELECT DISTINCT q.* FROM questions q "
            f"JOIN question_tags qt ON qt.question_id = q.id "
            f"WHERE qt.tag_id IN ({placeholders}) ORDER BY q.id"
        )
        params: tuple = tuple(tag_ids)
    else:  # AND：题目需关联全部标签
        sql = (
            f"SELECT q.* FROM questions q "
            f"JOIN question_tags qt ON qt.question_id = q.id "
            f"WHERE qt.tag_id IN ({placeholders}) "
            f"GROUP BY q.id HAVING COUNT(DISTINCT qt.tag_id) = ? ORDER BY q.id"
        )
        params = (*tag_ids, len(set(tag_ids)))
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    rows = db.query_all(sql, params)
    return [q for q in (from_row(Question, r) for r in rows) if q is not None]


def search_tags(db: Database, keyword: str) -> list[Tag]:
    """按关键字模糊搜索标签。"""
    rows = db.query_all(
        "SELECT * FROM tags WHERE name LIKE ? ORDER BY question_count DESC",
        (f"%{keyword}%",),
    )
    return [t for t in (from_row(Tag, r) for r in rows) if t is not None]


def tag_cloud(db: Database, *, top: int | None = None) -> list[TagCloudEntry]:
    """标签云：按使用频率（题目数）排序。"""
    sql = "SELECT id, name, color, question_count FROM tags ORDER BY question_count DESC, name"
    if top is not None:
        sql += f" LIMIT {int(top)}"
    rows = db.query_all(sql)
    return [
        TagCloudEntry(int(r["id"]), r["name"], r["color"], int(r["question_count"]))
        for r in rows
    ]


def tag_usage_stats(db: Database) -> dict[str, object]:
    """标签使用整体统计。"""
    total = db.query_one("SELECT COUNT(*) AS n FROM tags")
    used = db.query_one("SELECT COUNT(DISTINCT tag_id) AS n FROM question_tags")
    assoc = db.query_one("SELECT COUNT(*) AS n FROM question_tags")
    total_n = int(total["n"]) if total else 0
    used_n = int(used["n"]) if used else 0
    return {
        "total_tags": total_n,
        "used_tags": used_n,
        "unused_tags": total_n - used_n,
        "total_associations": int(assoc["n"]) if assoc else 0,
    }
