"""题库筛选与搜索（分页、多条件、排序）。"""

from __future__ import annotations

from apex_db import Database
from apex_db.models import Question, from_row

from .crud import deleted_question_ids
from .exceptions import InvalidSearchError
from .models import SearchFilter, SearchResult, SortBy

_SORT_SQL = {
    SortBy.CREATED: "created_at",
    SortBy.DIFFICULTY: "difficulty",
    SortBy.QUALITY: "quality_score",
    SortBy.ACCURACY: "(CASE WHEN review_count > 0 "
    "THEN CAST(correct_count AS REAL)/review_count ELSE 0 END)",
    SortBy.NEXT_REVIEW: "(SELECT next_review FROM memory_states m "
    "WHERE m.question_id = questions.id)",
}


def _build_where(
    query: str, flt: SearchFilter | None, deleted: set[int]
) -> tuple[str, list]:
    clauses: list[str] = []
    params: list = []

    if query:
        clauses.append("(content LIKE ? OR answer LIKE ?)")
        params.extend([f"%{query}%", f"%{query}%"])

    if flt:
        if flt.category:
            clauses.append("category = ?")
            params.append(flt.category)
        if flt.sub_category:
            clauses.append("sub_category = ?")
            params.append(flt.sub_category)
        if flt.min_difficulty is not None:
            clauses.append("difficulty >= ?")
            params.append(flt.min_difficulty)
        if flt.max_difficulty is not None:
            clauses.append("difficulty <= ?")
            params.append(flt.max_difficulty)
        if flt.source:
            clauses.append("source = ?")
            params.append(flt.source)
        if flt.min_quality is not None:
            clauses.append("quality_score >= ?")
            params.append(flt.min_quality)
        for field, value in (("is_premium", flt.is_premium),
                             ("is_classic", flt.is_classic),
                             ("is_mother_question", flt.is_mother)):
            if value is not None:
                clauses.append(f"{field} = ?")
                params.append(int(value))
        if flt.created_after:
            clauses.append("created_at >= ?")
            params.append(flt.created_after)
        if flt.created_before:
            clauses.append("created_at <= ?")
            params.append(flt.created_before)
        if flt.knowledge_id is not None:
            clauses.append(
                "id IN (SELECT question_id FROM question_knowledge WHERE knowledge_id = ?)"
            )
            params.append(flt.knowledge_id)
        if flt.tag_ids:
            mode = flt.tag_mode.upper()
            if mode not in ("AND", "OR"):
                raise InvalidSearchError("tag_mode 必须是 AND 或 OR。")
            placeholders = ",".join("?" for _ in flt.tag_ids)
            if mode == "OR":
                clauses.append(
                    f"id IN (SELECT question_id FROM question_tags WHERE tag_id IN ({placeholders}))"
                )
                params.extend(flt.tag_ids)
            else:
                clauses.append(
                    f"id IN (SELECT question_id FROM question_tags WHERE tag_id IN ({placeholders}) "
                    f"GROUP BY question_id HAVING COUNT(DISTINCT tag_id) = ?)"
                )
                params.extend(flt.tag_ids)
                params.append(len(set(flt.tag_ids)))

    if deleted:
        placeholders = ",".join("?" for _ in deleted)
        clauses.append(f"id NOT IN ({placeholders})")
        params.extend(sorted(deleted))

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def search_questions(
    db: Database,
    query: str = "",
    *,
    filter: SearchFilter | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: SortBy = SortBy.CREATED,
    descending: bool = True,
    include_deleted: bool = False,
) -> SearchResult:
    """分页搜索题库。

    Args:
        db: 数据库。
        query: 全文搜索关键词（匹配题干/答案）。
        filter: 筛选条件。
        page: 页码（1-based）。
        page_size: 每页数量。
        sort_by: 排序字段。
        descending: 是否降序。
        include_deleted: 是否包含软删除的题。

    Returns:
        :class:`SearchResult`。

    Raises:
        InvalidSearchError: 页码/页大小非法。

    Examples:
        >>> # search_questions(db, "导数", filter=SearchFilter(category="导数"))
        >>> True
        True
    """
    if page < 1 or page_size < 1:
        raise InvalidSearchError("page 与 page_size 必须 ≥ 1。")

    deleted = set() if include_deleted else deleted_question_ids(db)
    where, params = _build_where(query, filter, deleted)

    total_row = db.query_one(f"SELECT COUNT(*) AS n FROM questions{where}", tuple(params))
    total = int(total_row["n"]) if total_row else 0

    order = _SORT_SQL.get(sort_by, "created_at")
    direction = "DESC" if descending else "ASC"
    offset = (page - 1) * page_size
    rows = db.query_all(
        f"SELECT * FROM questions{where} ORDER BY {order} {direction}, id DESC "
        f"LIMIT ? OFFSET ?",
        (*params, page_size, offset),
    )
    questions = [q for q in (from_row(Question, r) for r in rows) if q is not None]
    return SearchResult(questions=questions, total=total, page=page, page_size=page_size)
