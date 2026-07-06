"""v2 迁移回归：遗留库 memory_states 的 NOT NULL 旧约束被自动修复，数据保留。"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database, migrate
from apex_db.crud import memory as memory_crud
from apex_db.crud import questions as questions_crud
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
    assert db.get_user_version() == 2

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
    assert db.get_user_version() == 2
    db.close()
