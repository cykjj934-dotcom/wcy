"""批量操作与统计测试。"""

from __future__ import annotations

from datetime import datetime

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.models import Attempt, Question
from apex_library import add_question, get_library_stats
from apex_library.batch import (
    batch_add,
    batch_classify,
    batch_delete,
    batch_tag,
    batch_update,
)
from apex_tags import TagManager


def test_batch_add_with_progress(db: Database) -> None:
    questions = [Question(content=f"题{i}", answer="") for i in range(5)]
    progress: list[int] = []
    result = batch_add(db, questions, progress_callback=lambda p, t: progress.append(p))
    assert result.success_count == 5
    assert progress[-1] == 100


def test_batch_add_dedup_failure(db: Database) -> None:
    add_question(db, Question(content="求函数 f(x)=x^2 的导数", answer=""))
    questions = [
        Question(content="求函数 f(x)=x^2 的导数", answer=""),  # 重复
        Question(content="全新的题目内容", answer=""),
    ]
    result = batch_add(db, questions, check_duplicate=True)
    assert result.success_count == 1
    assert result.fail_count == 1


def test_batch_update(db: Database) -> None:
    ids = [add_question(db, Question(content=f"题{i}", answer="")) for i in range(3)]
    result = batch_update(db, ids, category="导数")
    assert result.success_count == 3
    from apex_library import require_question

    assert all(require_question(db, i).category == "导数" for i in ids)


def test_batch_delete(db: Database) -> None:
    ids = [add_question(db, Question(content=f"题{i}", answer="")) for i in range(3)]
    result = batch_delete(db, ids, soft_delete=True)
    assert result.success_count == 3
    from apex_library import is_deleted

    assert all(is_deleted(db, i) for i in ids)


def test_batch_tag(db: Database) -> None:
    ids = [add_question(db, Question(content=f"题{i}", answer="")) for i in range(2)]
    mgr = TagManager(db)
    t = mgr.create_tag("批量标签")
    result = batch_tag(db, ids, [t.id])
    assert result.success_count == 2
    assert all(len(mgr.get_question_tags(i)) == 1 for i in ids)


def test_batch_classify(db: Database) -> None:
    ids = [
        add_question(db, Question(content="求函数 f(x)=x^3 的导数", answer="")),
        add_question(db, Question(content="化简 sin2x 三角函数", answer="")),
    ]
    result = batch_classify(db, ids, apply=True)
    assert result.success_count == 2
    from apex_library import require_question

    assert require_question(db, ids[0]).category == "导数"


def test_library_stats(db: Database) -> None:
    now = datetime(2026, 6, 21, 12, 0)
    a = add_question(db, Question(content="导数题", answer="", category="导数",
                                  difficulty=0.3, created_at=now.isoformat()))
    add_question(db, Question(content="压轴题", answer="", category="导数",
                              difficulty=0.9, is_premium=True, created_at=now.isoformat()))
    attempts_crud.create(db, Attempt(question_id=a, is_correct=False))

    stats = get_library_stats(db, now=now)
    assert stats.total == 2
    assert stats.by_category["导数"] == 2
    assert stats.difficulty_distribution["简单"] == 1
    assert stats.difficulty_distribution["压轴"] == 1
    assert stats.premium_count == 1
    assert stats.mistake_count == 1
    assert stats.today_added == 2


def test_stats_excludes_deleted(db: Database) -> None:
    from apex_library import delete_question

    a = add_question(db, Question(content="题A", answer=""))
    add_question(db, Question(content="题B", answer=""))
    delete_question(db, a, soft_delete=True)
    assert get_library_stats(db).total == 1
