"""apex-db 表结构与 CRUD 测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database, RecordNotFoundError, TransactionError
from apex_db.crud import (
    attempts,
    gamify,
    jobs,
    knowledge,
    memory,
    questions,
    reviews,
    solutions,
)
from apex_db.models import (
    Achievement,
    Attempt,
    DailyRecord,
    Job,
    KnowledgeTag,
    MemoryState,
    Question,
    Review,
    Solution,
)

EXPECTED_TABLES = {
    "questions", "solutions", "knowledge_tags", "question_knowledge",
    "links", "tags", "question_tags", "attempts", "memory_states",
    "user_stats", "achievements", "daily_records", "jobs", "api_usage",
    "reviews", "system_config",
}


def test_all_tables_created(db: Database) -> None:
    assert EXPECTED_TABLES.issubset(set(db.table_names()))


def test_wal_mode_enabled(tmp_path: Path) -> None:
    database = Database(tmp_path / "wal.db", wal_mode=True)
    database.initialize()
    row = database.execute("PRAGMA journal_mode").fetchone()
    assert str(next(iter(row.values()))).lower() == "wal"
    database.close()


def test_question_crud_roundtrip(db: Database) -> None:
    qid = questions.create(db, Question(content="求导", answer="f'(x)", category="导数"))
    assert qid > 0
    q = questions.require(db, qid)
    assert q.content == "求导"
    assert q.created_at is not None and q.updated_at is not None

    assert questions.update(db, qid, difficulty=0.8, is_classic=True)
    q2 = questions.require(db, qid)
    assert q2.difficulty == 0.8
    assert q2.is_classic is True  # 0/1 还原为 bool

    assert questions.delete(db, qid)
    assert questions.get(db, qid) is None


def test_require_missing_raises(db: Database) -> None:
    with pytest.raises(RecordNotFoundError):
        questions.require(db, 99999)


def test_question_filters(db: Database) -> None:
    questions.create(db, Question(content="A", answer="", category="函数", difficulty=0.2))
    questions.create(db, Question(content="B", answer="", category="函数", difficulty=0.9))
    questions.create(db, Question(content="C", answer="", category="数列"))
    funcs = questions.list_by_category(db, "函数")
    assert len(funcs) == 2
    assert funcs[0].difficulty <= funcs[1].difficulty  # 按难度升序


def test_mother_and_variants(db: Database) -> None:
    mother = questions.create(
        db, Question(content="母题", answer="", is_mother_question=True, comprehensiveness=0.9)
    )
    questions.create(db, Question(content="变式1", answer="", parent_id=mother))
    questions.create(db, Question(content="变式2", answer="", parent_id=mother))
    assert len(questions.list_mother_questions(db)) == 1
    assert len(questions.list_variants(db, mother)) == 2


def test_record_review_updates_counts(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    questions.record_review(db, qid, correct=True)
    questions.record_review(db, qid, correct=False)
    q = questions.require(db, qid)
    assert q.review_count == 2
    assert q.correct_count == 1
    assert q.last_reviewed_at is not None


def test_solution_multi_and_optimal(db: Database) -> None:
    qid = questions.create(db, Question(content="一题多解", answer=""))
    s1 = solutions.create(db, Solution(question_id=qid, method_name="分类讨论", content="...", order_index=1))
    s2 = solutions.create(db, Solution(question_id=qid, method_name="数形结合", content="...", order_index=0))
    sols = solutions.list_for_question(db, qid)
    assert [s.id for s in sols] == [s2, s1]  # 按 order_index 排序

    assert solutions.set_optimal(db, s1)
    opt = solutions.get_optimal(db, qid)
    assert opt is not None and opt.id == s1
    # 切换最优解，旧的应被清除
    solutions.set_optimal(db, s2)
    assert solutions.get_optimal(db, qid).id == s2


def test_solution_cascade_delete(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    solutions.create(db, Solution(question_id=qid, method_name="m", content="c"))
    questions.delete(db, qid)
    assert solutions.list_for_question(db, qid) == []


def test_knowledge_hierarchy_and_link(db: Database) -> None:
    root = knowledge.create(db, KnowledgeTag(name="函数", category="函数"))
    child = knowledge.create(db, KnowledgeTag(name="导数应用", category="函数", parent_id=root))
    assert len(knowledge.list_children(db, root)) == 1
    assert len(knowledge.list_children(db, None)) == 1  # 顶层只有 root

    qid = questions.create(db, Question(content="x", answer=""))
    link_id = knowledge.link_question(db, qid, child, importance=0.9)
    assert link_id > 0
    # 重复关联返回 0
    assert knowledge.link_question(db, qid, child) == 0
    # question_count 被维护
    assert knowledge.get(db, child).question_count == 1
    tags = knowledge.knowledge_for_question(db, qid)
    assert len(tags) == 1 and tags[0].name == "导数应用"


def test_attempts_accuracy_and_mistakes(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    attempts.create(db, Attempt(question_id=qid, is_correct=True))
    attempts.create(db, Attempt(question_id=qid, is_correct=False, mistake_type="计算错"))
    attempts.create(db, Attempt(question_id=qid, is_correct=False, mistake_type="计算错"))
    assert attempts.accuracy_for_question(db, qid) == pytest.approx(1 / 3, abs=1e-3)
    assert attempts.mistake_distribution(db) == {"计算错": 2}


def test_memory_state_upsert_and_due(db: Database) -> None:
    qid = questions.create(db, Question(content="x", answer=""))
    sid = memory.upsert(db, MemoryState(question_id=qid, stability=1.0, next_review="2026-01-01T00:00:00", is_due=False))
    # 再次 upsert 应更新而非新建
    sid2 = memory.upsert(db, MemoryState(question_id=qid, stability=5.0, next_review="2999-01-01T00:00:00", is_due=False))
    assert sid == sid2
    st = memory.get_for_question(db, qid)
    assert st.stability == 5.0
    # 到期查询：next_review 在过去
    due = memory.due_questions(db, now_iso="2026-06-01T00:00:00")
    assert len(due) == 0  # next_review 是 2999，未到期
    memory.update(db, sid, next_review="2025-01-01T00:00:00")
    assert memory.count_due(db, now_iso="2026-06-01T00:00:00") == 1


def test_gamify_xp_and_level(db: Database) -> None:
    stats = gamify.get_stats(db)
    assert stats.level == 1
    gamify.add_xp(db, 250)
    stats = gamify.get_stats(db)
    assert stats.total_xp == 250
    assert stats.level == 3  # 250 // 100 + 1


def test_gamify_achievements(db: Database) -> None:
    aid = gamify.create_achievement(db, Achievement(name="百题斩", condition_type="questions", condition_value=100, xp_reward=50))
    assert aid > 0
    # 重名返回 0
    assert gamify.create_achievement(db, Achievement(name="百题斩")) == 0
    assert gamify.unlock_achievement(db, aid)
    unlocked = gamify.list_achievements(db, unlocked=True)
    assert len(unlocked) == 1 and unlocked[0].is_unlocked is True


def test_gamify_daily_accumulates(db: Database) -> None:
    gamify.upsert_daily(db, DailyRecord(date="2026-06-21", xp_earned=30, questions_done=3))
    gamify.upsert_daily(db, DailyRecord(date="2026-06-21", xp_earned=20, questions_done=2))
    rec = gamify.get_daily(db, "2026-06-21")
    assert rec.xp_earned == 50 and rec.questions_done == 5


def test_jobs_lifecycle(db: Database) -> None:
    jid = jobs.create(db, Job(job_type="import", filename="bank.json", total_count=100))
    jobs.mark_running(db, jid)
    jobs.update_progress(db, jid, 0.5)
    assert jobs.get(db, jid).status == "running"
    jobs.mark_completed(db, jid, result_path="/tmp/out.json")
    j = jobs.get(db, jid)
    assert j.status == "completed" and j.progress == 1.0
    assert len(jobs.list_by_status(db, "completed")) == 1


def test_jobs_failure(db: Database) -> None:
    jid = jobs.create(db, Job(job_type="analysis"))
    jobs.mark_failed(db, jid, "网络超时")
    j = jobs.get(db, jid)
    assert j.status == "failed" and j.error_log == "网络超时"


def test_reviews_and_config_and_usage(db: Database) -> None:
    rid = reviews.create(db, Review(review_type="weekly", period_start="2026-06-14", period_end="2026-06-20", title="本周复盘"))
    assert reviews.latest(db, "weekly").id == rid

    reviews.set_config(db, "grade", "高三")
    reviews.set_config(db, "grade", "高二")  # 覆盖
    assert reviews.get_config(db, "grade") == "高二"
    assert reviews.get_config(db, "missing", "默认") == "默认"

    reviews.record_api_usage(db, "2026-06-21", "deepseek-reasoner", calls=1, tokens_in=100, cost=0.01)
    reviews.record_api_usage(db, "2026-06-21", "deepseek-reasoner", calls=1, tokens_in=50, cost=0.005)
    usage = reviews.usage_for_date(db, "2026-06-21")
    assert len(usage) == 1 and usage[0].calls_count == 2
    assert reviews.total_cost(db) == pytest.approx(0.015)


def test_transaction_rollback(db: Database) -> None:
    qid = questions.create(db, Question(content="keep", answer=""))
    before = questions.count_all(db)
    with pytest.raises(TransactionError):
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO questions (content, answer, created_at, updated_at) "
                "VALUES ('temp', '', '2026', '2026')"
            )
            # 故意触发错误：插入违反 NOT NULL 的 content
            conn.execute(
                "INSERT INTO questions (content, created_at, updated_at) VALUES (NULL, '2026', '2026')"
            )
    # 回滚后整批都不应写入
    assert questions.count_all(db) == before
    assert questions.require(db, qid).content == "keep"


def test_integrity_check(db: Database) -> None:
    assert db.integrity_check() is True
    db.ensure_integrity()  # 不抛异常


def test_vacuum_and_checkpoint(db: Database) -> None:
    db.checkpoint()
    db.vacuum()  # 不应抛异常


def test_context_manager(tmp_path: Path) -> None:
    with Database(tmp_path / "ctx.db") as database:
        database.initialize()
        assert "questions" in database.table_names()
