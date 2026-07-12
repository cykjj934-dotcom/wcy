"""迁移回归：v2 修复 memory_states 旧约束；v3 补 questions 题型列。"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database, migrate
from apex_db.crud import memory as memory_crud
from apex_db.crud import questions as questions_crud
from apex_db.database import CURRENT_SCHEMA_VERSION
from apex_db.models import MemoryState, Question


def _legacy_db(path: Path) -> Database:
    """构造一个 memory_states 为旧 NOT NULL schema 的 v1 库。"""
    db = Database(path)
    db.initialize()
    # 用旧 schema 覆盖 memory_states（模拟遗留库）
    with db.transaction() as conn:
        conn.execute("DROP TABLE memory_states")
        conn.execute(
            "CREATE TABLE memory_states ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "question_id INTEGER NOT NULL UNIQUE REFERENCES questions(id) ON DELETE CASCADE, "
            "stability REAL NOT NULL DEFAULT 0.0, difficulty REAL NOT NULL DEFAULT 0.0, "
            "retrievability REAL NOT NULL DEFAULT 0.0, repetitions INTEGER NOT NULL DEFAULT 0, "
            "lapses INTEGER NOT NULL DEFAULT 0, "
            "last_review TIMESTAMP NOT NULL, next_review TIMESTAMP NOT NULL, "
            "is_due INTEGER NOT NULL DEFAULT 1)")
    db.set_user_version(1)
    return db


def test_v2_migration_fixes_not_null_and_allows_new_question(tmp_path: Path) -> None:
    db = _legacy_db(tmp_path / "legacy.db")
    qid = questions_crud.create(db, Question(content="题", answer="1", category="函数"))
    # 旧库写一条带时间的记忆状态
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO memory_states (question_id, last_review, next_review) VALUES (?, ?, ?)",
            (qid, "2026-01-01T00:00:00", "2026-01-02T00:00:00"))

    # 迁移
    migrate(db)
    assert db.get_user_version() == CURRENT_SCHEMA_VERSION

    # 旧数据保留
    state = memory_crud.get_for_question(db, qid)
    assert state is not None and state.last_review == "2026-01-01T00:00:00"

    # 关键：现在可以写 last_review/next_review 为 NULL 的新记忆状态（旧库会崩）
    q2 = questions_crud.create(db, Question(content="新题", answer="2", category="数列"))
    memory_crud.upsert(db, MemoryState(question_id=q2))  # last_review/next_review 默认 None
    assert memory_crud.get_for_question(db, q2) is not None
    db.close()


def test_v2_migration_noop_on_fresh_db(tmp_path: Path) -> None:
    """全新库 schema 本就规范，迁移幂等（不报错、版本到位）。"""
    db = Database(tmp_path / "fresh.db")
    db.initialize()
    migrate(db)
    assert db.get_user_version() == CURRENT_SCHEMA_VERSION
    db.close()


def test_v3_migration_adds_question_type_columns(tmp_path: Path) -> None:
    """v2 遗留库（questions 没有题型列）迁移后补齐 question_type/options，数据保留。"""
    db = Database(tmp_path / "v2.db")
    db.initialize()
    # 模拟 v2 库：把 questions 重建为无题型列的旧结构
    with db.transaction() as conn:
        conn.execute("DROP TABLE questions")
        conn.execute(
            "CREATE TABLE questions ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL, "
            "answer TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '', "
            "sub_category TEXT NOT NULL DEFAULT '', difficulty REAL NOT NULL DEFAULT 0.5, "
            "source TEXT NOT NULL DEFAULT 'manual', parent_id INTEGER, "
            "is_premium INTEGER NOT NULL DEFAULT 0, quality_score REAL NOT NULL DEFAULT 0.0, "
            "comprehensiveness REAL NOT NULL DEFAULT 0.0, is_classic INTEGER NOT NULL DEFAULT 0, "
            "is_mother_question INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, "
            "updated_at TEXT NOT NULL, last_reviewed_at TEXT, "
            "review_count INTEGER NOT NULL DEFAULT 0, correct_count INTEGER NOT NULL DEFAULT 0)")
        conn.execute(
            "INSERT INTO questions (content, answer, created_at, updated_at) "
            "VALUES ('旧题', '42', '2026-01-01', '2026-01-01')")
    db.set_user_version(2)

    migrate(db)
    assert db.get_user_version() == CURRENT_SCHEMA_VERSION

    row = db.query_one("SELECT content, question_type, options FROM questions")
    assert row["content"] == "旧题"
    assert row["question_type"] == "fill"
    assert row["options"] == "[]"
    # 新列可正常走 CRUD 写入选择题
    qid = questions_crud.create(db, Question(
        content="新选择题", answer="B", question_type="single_choice",
        options='[{"key":"A","text":"1"},{"key":"B","text":"2"}]'))
    q = questions_crud.get(db, qid)
    assert q.question_type == "single_choice"
    db.close()
