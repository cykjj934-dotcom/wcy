"""题目业务层 CRUD。

在 apex-db 之上提供更高层的操作：添加时可初始化 FSRS 记忆状态、聚合详情、
软删除（不改 schema，用 system_config 维护已删除集合，可恢复）。
"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import memory as memory_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import reviews as reviews_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import MemoryState, Question
from apex_tags import TagManager

from .duplicate import find_duplicates
from .exceptions import DuplicateQuestionError, QuestionNotFoundError
from .models import QuestionDetail

# system_config 中存放已软删除题目 id 的键。
_DELETED_KEY = "library:deleted_ids"


def _deleted_ids(db: Database) -> set[int]:
    raw = reviews_crud.get_config(db, _DELETED_KEY, "[]")
    try:
        return {int(x) for x in json.loads(raw)}
    except (json.JSONDecodeError, TypeError, ValueError):
        return set()


def _save_deleted(db: Database, ids: set[int]) -> None:
    reviews_crud.set_config(db, _DELETED_KEY, json.dumps(sorted(ids)))


def add_question(
    db: Database,
    question: Question,
    *,
    init_memory: bool = True,
    check_duplicate: bool = False,
    duplicate_threshold: float = 0.92,
) -> int:
    """添加新题，可选初始化 FSRS 记忆状态与重复检测。

    Args:
        db: 数据库。
        question: 待添加题目。
        init_memory: 是否创建初始记忆状态（新题，待复习）。
        check_duplicate: 是否在添加前检测重复。
        duplicate_threshold: 重复判定阈值。

    Returns:
        新题目 id。

    Raises:
        DuplicateQuestionError: 检测到重复且 check_duplicate=True。

    Examples:
        >>> # add_question(db, Question(content="求导", answer="2x"))
        >>> True
        True
    """
    if check_duplicate:
        dups = find_duplicates(db, question.content, threshold=duplicate_threshold)
        if dups:
            raise DuplicateQuestionError(
                f"检测到 {len(dups)} 道相似题（最高相似度 {dups[0].similarity}）。\n"
                f"修复建议：确认是否重复，或调低相似度后重试。"
            )
    qid = questions_crud.create(db, question)
    if init_memory:
        memory_crud.upsert(db, MemoryState(question_id=qid, is_due=True))
    return qid


def update_question(db: Database, question_id: int, **changes: object) -> bool:
    """更新题目字段。"""
    require_question(db, question_id)
    return questions_crud.update(db, question_id, **changes)


def delete_question(db: Database, question_id: int, *, soft_delete: bool = True) -> bool:
    """删除题目。

    Args:
        db: 数据库。
        question_id: 题目 id。
        soft_delete: True 软删除（标记，可恢复）；False 硬删除（级联）。

    Returns:
        是否成功。
    """
    require_question(db, question_id, allow_deleted=True)
    if soft_delete:
        ids = _deleted_ids(db)
        ids.add(question_id)
        _save_deleted(db, ids)
        return True
    # 硬删除：同时清理软删除标记。
    ids = _deleted_ids(db)
    ids.discard(question_id)
    _save_deleted(db, ids)
    return questions_crud.delete(db, question_id)


def restore_question(db: Database, question_id: int) -> bool:
    """恢复软删除的题目。"""
    ids = _deleted_ids(db)
    if question_id in ids:
        ids.discard(question_id)
        _save_deleted(db, ids)
        return True
    return False


def is_deleted(db: Database, question_id: int) -> bool:
    """题目是否已被软删除。"""
    return question_id in _deleted_ids(db)


def deleted_question_ids(db: Database) -> set[int]:
    """返回所有软删除的题目 id。"""
    return _deleted_ids(db)


def get_question(db: Database, question_id: int) -> Question | None:
    """获取题目（软删除的返回 None，除非用 get_question_detail）。"""
    if is_deleted(db, question_id):
        return None
    return questions_crud.get(db, question_id)


def require_question(
    db: Database, question_id: int, *, allow_deleted: bool = False
) -> Question:
    """获取题目，不存在抛 :class:`QuestionNotFoundError`。"""
    q = questions_crud.get(db, question_id)
    if q is None:
        raise QuestionNotFoundError(f"题目不存在：id={question_id}。")
    if not allow_deleted and is_deleted(db, question_id):
        raise QuestionNotFoundError(f"题目已删除：id={question_id}（可恢复）。")
    return q


def get_question_detail(db: Database, question_id: int) -> QuestionDetail:
    """获取题目完整详情（解法/知识点/标签/链接/记忆/作答历史）。

    Raises:
        QuestionNotFoundError: 题目不存在。
    """
    q = require_question(db, question_id, allow_deleted=True)
    links: list = []
    try:
        from apex_links import LinkManager

        links = LinkManager(db).get_links(question_id, "both")
    except Exception:  # noqa: BLE001 - 链接不可用不应阻断详情
        links = []
    return QuestionDetail(
        question=q,
        solutions=solutions_crud.list_for_question(db, question_id),
        knowledge_points=knowledge_crud.knowledge_for_question(db, question_id),
        tags=TagManager(db).get_question_tags(question_id),
        links=links,
        memory_state=memory_crud.get_for_question(db, question_id),
        attempts=attempts_crud.list_for_question(db, question_id),
    )
