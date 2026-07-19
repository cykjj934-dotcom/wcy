"""题目（questions）CRUD。"""

from __future__ import annotations

import logging

from ..database import Database
from ..models import Question, from_row
from . import _engine as E

logger = logging.getLogger("apex.db.questions")

_TABLE = "questions"


def create(db: Database, question: Question) -> int:
    """创建题目，自动填充创建/更新时间，返回新 id。"""
    now = E.now_iso()
    question.created_at = question.created_at or now
    question.updated_at = now
    return E.insert(db, _TABLE, question)


def get(db: Database, question_id: int) -> Question | None:
    """按 id 获取题目。"""
    return E.get_by_id(db, _TABLE, Question, question_id)


def require(db: Database, question_id: int) -> Question:
    """按 id 获取题目，不存在则抛 RecordNotFoundError。"""
    return E.require_by_id(db, _TABLE, Question, question_id)


def update(db: Database, question_id: int, **changes: object) -> bool:
    """更新题目字段，自动刷新 updated_at。"""
    changes.setdefault("updated_at", E.now_iso())
    return E.update_fields(db, _TABLE, question_id, dict(changes))


def delete(db: Database, question_id: int) -> bool:
    """删除题目（级联删除其解法、关联、链接）。"""
    return E.delete_by_id(db, _TABLE, question_id)


def list_by_category(
    db: Database, category: str, *, limit: int | None = None, offset: int = 0
) -> list[Question]:
    """按一级分类列出题目。"""
    return E.list_rows(
        db, _TABLE, Question, where="category = ?", params=(category,),
        order_by="difficulty ASC, id DESC", limit=limit, offset=offset,
    )


def list_mother_questions(db: Database, *, limit: int | None = None) -> list[Question]:
    """列出母题（可衍生大量变式的题）。"""
    return E.list_rows(
        db, _TABLE, Question, where="is_mother_question = 1",
        order_by="comprehensiveness DESC", limit=limit,
    )


def list_variants(db: Database, parent_id: int) -> list[Question]:
    """列出某道题的所有变式题。"""
    return E.list_rows(
        db, _TABLE, Question, where="parent_id = ?", params=(parent_id,),
        order_by="id ASC",
    )


def search(db: Database, keyword: str, *, limit: int = 50) -> list[Question]:
    """按题干关键字搜索（FTS5 优先，LIKE 兜底）。"""
    try:
        rows = db.query_all(
            "SELECT q.* FROM questions_fts fts "
            "JOIN questions q ON q.id = fts.rowid "
            "WHERE questions_fts MATCH ? "
            "ORDER BY rank LIMIT ?",
            (keyword, limit),
        )
        return [from_row(Question, r) for r in rows if r]
    except Exception:
        # FTS5 不可用时回退到 LIKE
        logger.warning("FTS5 全文检索不可用，回退 LIKE 模糊匹配：%r", keyword)
        return E.list_rows(
            db, _TABLE, Question, where="content LIKE ?", params=(f"%{keyword}%",),
            limit=limit,
        )


def record_review(db: Database, question_id: int, *, correct: bool) -> bool:
    """记录一次复习结果：累加复习次数/正确数，更新最近复习时间。"""
    q = require(db, question_id)
    return update(
        db,
        question_id,
        review_count=q.review_count + 1,
        correct_count=q.correct_count + (1 if correct else 0),
        last_reviewed_at=E.now_iso(),
    )


def count_all(db: Database) -> int:
    """题目总数。"""
    return E.count(db, _TABLE)
