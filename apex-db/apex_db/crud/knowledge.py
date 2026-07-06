"""知识点（knowledge_tags）与题目-知识点关联（question_knowledge）CRUD。"""

from __future__ import annotations

from ..database import Database
from ..models import KnowledgeTag, QuestionKnowledge
from . import _engine as E

_TABLE = "knowledge_tags"
_LINK_TABLE = "question_knowledge"


def create(db: Database, tag: KnowledgeTag) -> int:
    """创建知识点标签，返回新 id。"""
    return E.insert(db, _TABLE, tag)


def get(db: Database, knowledge_id: int) -> KnowledgeTag | None:
    """按 id 获取知识点。"""
    return E.get_by_id(db, _TABLE, KnowledgeTag, knowledge_id)


def update(db: Database, knowledge_id: int, **changes: object) -> bool:
    """更新知识点字段。"""
    return E.update_fields(db, _TABLE, knowledge_id, dict(changes))


def delete(db: Database, knowledge_id: int) -> bool:
    """删除知识点。"""
    return E.delete_by_id(db, _TABLE, knowledge_id)


def list_children(db: Database, parent_id: int | None) -> list[KnowledgeTag]:
    """列出某知识点的直接子节点（parent_id 为 None 列出顶层）。"""
    if parent_id is None:
        return E.list_rows(
            db, _TABLE, KnowledgeTag, where="parent_id IS NULL", order_by="importance DESC"
        )
    return E.list_rows(
        db, _TABLE, KnowledgeTag, where="parent_id = ?", params=(parent_id,),
        order_by="importance DESC",
    )


def list_by_category(db: Database, category: str) -> list[KnowledgeTag]:
    """按大分类列出知识点。"""
    return E.list_rows(
        db, _TABLE, KnowledgeTag, where="category = ?", params=(category,),
        order_by="importance DESC",
    )


def find_by_name(db: Database, name: str) -> KnowledgeTag | None:
    """按名称精确查找知识点。"""
    rows = E.list_rows(db, _TABLE, KnowledgeTag, where="name = ?", params=(name,), limit=1)
    return rows[0] if rows else None


def link_question(
    db: Database, question_id: int, knowledge_id: int, *, importance: float = 0.5,
    role: str = "核心考点",
) -> int:
    """关联题目与知识点（多对多），同时维护知识点的 question_count。

    Returns:
        新关联记录 id；若已存在（UNIQUE 冲突）返回 0。
    """
    link = QuestionKnowledge(
        question_id=question_id, knowledge_id=knowledge_id,
        importance=importance, role=role,
    )
    with db.transaction() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO question_knowledge "
            "(question_id, knowledge_id, importance, role) VALUES (?, ?, ?, ?)",
            (question_id, knowledge_id, importance, role),
        )
        if cur.rowcount > 0:
            conn.execute(
                "UPDATE knowledge_tags SET question_count = question_count + 1 WHERE id = ?",
                (knowledge_id,),
            )
            return int(cur.lastrowid)
    return 0


def knowledge_for_question(db: Database, question_id: int) -> list[KnowledgeTag]:
    """获取某题关联的所有知识点。"""
    rows = db.query_all(
        "SELECT k.* FROM knowledge_tags k "
        "JOIN question_knowledge qk ON qk.knowledge_id = k.id "
        "WHERE qk.question_id = ? ORDER BY qk.importance DESC",
        (question_id,),
    )
    from ..models import from_row

    return [t for t in (from_row(KnowledgeTag, r) for r in rows) if t is not None]


def questions_for_knowledge(db: Database, knowledge_id: int) -> list[int]:
    """获取关联某知识点的所有题目 id。"""
    rows = db.query_all(
        "SELECT question_id FROM question_knowledge WHERE knowledge_id = ?",
        (knowledge_id,),
    )
    return [int(r["question_id"]) for r in rows]
