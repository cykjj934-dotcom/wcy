"""题库 CRUD 测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import memory as memory_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import KnowledgeTag, Question, Solution
from apex_library import (
    DuplicateQuestionError,
    QuestionNotFoundError,
    add_question,
    delete_question,
    get_question,
    get_question_detail,
    is_deleted,
    require_question,
    restore_question,
    update_question,
)


def test_add_question_inits_memory(db: Database) -> None:
    qid = add_question(db, Question(content="求 x^2 的导数", answer="2x", category="导数"))
    assert qid > 0
    # 自动初始化了 FSRS 记忆状态
    assert memory_crud.get_for_question(db, qid) is not None


def test_add_without_memory(db: Database) -> None:
    qid = add_question(db, Question(content="题", answer=""), init_memory=False)
    assert memory_crud.get_for_question(db, qid) is None


def test_add_duplicate_detection(db: Database) -> None:
    add_question(db, Question(content="求函数 f(x)=x^2 的导数", answer="2x"))
    with pytest.raises(DuplicateQuestionError):
        add_question(db, Question(content="求函数 f(x)=x^2 的导数", answer="2x"),
                     check_duplicate=True)


def test_update_question(db: Database) -> None:
    qid = add_question(db, Question(content="题", answer=""))
    assert update_question(db, qid, difficulty=0.8, category="导数")
    assert require_question(db, qid).difficulty == 0.8


def test_update_missing(db: Database) -> None:
    with pytest.raises(QuestionNotFoundError):
        update_question(db, 9999, difficulty=0.5)


def test_soft_delete_and_restore(db: Database) -> None:
    qid = add_question(db, Question(content="题", answer=""))
    assert delete_question(db, qid, soft_delete=True)
    assert is_deleted(db, qid) is True
    assert get_question(db, qid) is None  # 软删除后 get 返回 None
    # 但底层数据还在，可恢复
    assert restore_question(db, qid)
    assert is_deleted(db, qid) is False
    assert get_question(db, qid) is not None


def test_hard_delete(db: Database) -> None:
    qid = add_question(db, Question(content="题", answer=""))
    assert delete_question(db, qid, soft_delete=False)
    from apex_db.crud import questions as qc

    assert qc.get(db, qid) is None  # 真正删除


def test_require_deleted_raises(db: Database) -> None:
    qid = add_question(db, Question(content="题", answer=""))
    delete_question(db, qid, soft_delete=True)
    with pytest.raises(QuestionNotFoundError):
        require_question(db, qid)
    # allow_deleted 可获取
    assert require_question(db, qid, allow_deleted=True) is not None


def test_get_question_detail(db: Database) -> None:
    qid = add_question(db, Question(content="求导数", answer="2x", category="导数"))
    k = knowledge_crud.create(db, KnowledgeTag(name="导数运算", category="导数"))
    knowledge_crud.link_question(db, qid, k)
    solutions_crud.create(db, Solution(question_id=qid, method_name="求导法则", content="..."))

    detail = get_question_detail(db, qid)
    assert detail.question.id == qid
    assert len(detail.solutions) == 1
    assert len(detail.knowledge_points) == 1
    assert detail.memory_state is not None
    assert detail.accuracy == 0.0  # 无作答


def test_detail_accuracy(db: Database) -> None:
    from apex_db.crud import attempts as ac
    from apex_db.models import Attempt

    qid = add_question(db, Question(content="题", answer=""))
    ac.create(db, Attempt(question_id=qid, is_correct=True))
    ac.create(db, Attempt(question_id=qid, is_correct=False))
    assert get_question_detail(db, qid).accuracy == 0.5
