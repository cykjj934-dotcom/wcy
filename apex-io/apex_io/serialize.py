"""题目及其关联数据的序列化/反序列化（导入导出共享）。

按 :class:`ExportContent` 选择性地把题目连同解法、知识点、记忆状态、作答历史序列化为
可移植的 dict；反序列化时重建题目与关联数据。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import memory as memory_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Attempt, KnowledgeTag, MemoryState, Question, Solution

from .models import ExportContent

# 导出的题目核心字段。
_QUESTION_FIELDS = (
    "content", "answer", "category", "sub_category", "difficulty", "source",
    "parent_id", "is_premium", "quality_score", "comprehensiveness", "is_classic",
    "is_mother_question",
)


def serialize_question(db: Database, q: Question, content: ExportContent) -> dict[str, Any]:
    """把一道题及其关联数据序列化为 dict。"""
    data: dict[str, Any] = {f: getattr(q, f) for f in _QUESTION_FIELDS}
    if not content.answer:
        data["answer"] = ""

    if content.solutions and q.id is not None:
        data["solutions"] = [
            {"method_name": s.method_name, "content": s.content, "method_type": s.method_type,
             "method_category": s.method_category, "key_steps": s.key_steps,
             "difficulty": s.difficulty, "is_optimal": s.is_optimal,
             "computation_load": s.computation_load, "notes": s.notes}
            for s in solutions_crud.list_for_question(db, q.id)
        ]
    if content.knowledge and q.id is not None:
        data["knowledge"] = [
            {"name": t.name, "category": t.category}
            for t in knowledge_crud.knowledge_for_question(db, q.id)
        ]
    if content.memory_state and q.id is not None:
        state = memory_crud.get_for_question(db, q.id)
        if state is not None:
            data["memory_state"] = {
                "stability": state.stability, "difficulty": state.difficulty,
                "retrievability": state.retrievability, "repetitions": state.repetitions,
                "lapses": state.lapses, "last_review": state.last_review,
                "next_review": state.next_review, "is_due": state.is_due,
            }
    if content.attempts and q.id is not None:
        data["attempts"] = [
            {"is_correct": a.is_correct, "user_answer": a.user_answer,
             "duration_seconds": a.duration_seconds, "review_type": a.review_type,
             "rating": a.rating, "mistake_type": a.mistake_type, "created_at": a.created_at}
            for a in attempts_crud.list_for_question(db, q.id)
        ]
    return data


def deserialize_question(db: Database, data: dict[str, Any]) -> int:
    """从 dict 重建题目及其关联数据，返回新题目 id。"""
    q = Question(
        content=str(data.get("content", "")),
        answer=str(data.get("answer", "")),
        category=str(data.get("category", "")),
        sub_category=str(data.get("sub_category", "")),
        difficulty=float(data.get("difficulty", 0.5)),
        source=str(data.get("source", "imported")),
        is_premium=bool(data.get("is_premium", False)),
        quality_score=float(data.get("quality_score", 0.0)),
        comprehensiveness=float(data.get("comprehensiveness", 0.0)),
        is_classic=bool(data.get("is_classic", False)),
        is_mother_question=bool(data.get("is_mother_question", False)),
    )
    qid = questions_crud.create(db, q)
    _restore_related(db, qid, data)
    return qid


def _restore_related(db: Database, qid: int, data: dict[str, Any]) -> None:
    for s in data.get("solutions", []):
        solutions_crud.create(db, Solution(
            question_id=qid, method_name=str(s.get("method_name", "解法")),
            content=str(s.get("content", "")), method_type=str(s.get("method_type", "通用解")),
            method_category=str(s.get("method_category", "")), key_steps=str(s.get("key_steps", "[]")),
            difficulty=float(s.get("difficulty", 0.5)), is_optimal=bool(s.get("is_optimal", False)),
            computation_load=float(s.get("computation_load", 0.5)), notes=str(s.get("notes", "")),
        ))
    for k in data.get("knowledge", []):
        name = str(k.get("name", "")).strip()
        if not name:
            continue
        tag = knowledge_crud.find_by_name(db, name)
        kid = tag.id if tag else knowledge_crud.create(
            db, KnowledgeTag(name=name, category=str(k.get("category", "")))
        )
        knowledge_crud.link_question(db, knowledge_id=kid, question_id=qid)
    state = data.get("memory_state")
    if isinstance(state, dict):
        memory_crud.upsert(db, MemoryState(
            question_id=qid, stability=float(state.get("stability", 0.0)),
            difficulty=float(state.get("difficulty", 0.0)),
            retrievability=float(state.get("retrievability", 0.0)),
            repetitions=int(state.get("repetitions", 0)), lapses=int(state.get("lapses", 0)),
            last_review=state.get("last_review"), next_review=state.get("next_review"),
            is_due=bool(state.get("is_due", True)),
        ))
    for a in data.get("attempts", []):
        attempts_crud.create(db, Attempt(
            question_id=qid, is_correct=bool(a.get("is_correct", False)),
            user_answer=str(a.get("user_answer", "")),
            duration_seconds=int(a.get("duration_seconds", 0)),
            review_type=str(a.get("review_type", "新学")), rating=str(a.get("rating", "good")),
            mistake_type=a.get("mistake_type"), created_at=a.get("created_at"),
        ))
