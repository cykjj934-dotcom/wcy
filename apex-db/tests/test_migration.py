"""数据库版本迁移测试。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from apex_db import CURRENT_SCHEMA_VERSION, Database, MigrationError
from apex_db.migration import migrate, needs_migration


def test_fresh_db_at_current_version(tmp_path: Path) -> None:
    db = Database(tmp_path / "v.db")
    db.initialize()
    migrate(db)
    assert db.get_user_version() == CURRENT_SCHEMA_VERSION
    assert needs_migration(db) is False
    db.close()


def test_migration_applies_in_order(tmp_path: Path) -> None:
    db = Database(tmp_path / "m.db")
    db.initialize()
    db.set_user_version(1)

    applied: list[int] = []

    def _v2(conn: sqlite3.Connection) -> None:
        conn.execute("ALTER TABLE questions ADD COLUMN tag_note TEXT DEFAULT ''")
        applied.append(2)

    def _v3(conn: sqlite3.Connection) -> None:
        conn.execute("CREATE TABLE extra (id INTEGER PRIMARY KEY)")
        applied.append(3)

    final = migrate(db, target_version=3, migrations=[(2, _v2), (3, _v3)])
    assert final == 3
    assert applied == [2, 3]
    assert db.get_user_version() == 3
    # 新列与新表确实存在
    cols = [r["name"] for r in db.execute("PRAGMA table_info(questions)").fetchall()]
    assert "tag_note" in cols
    assert "extra" in db.table_names()
    db.close()


def test_migration_preserves_data(tmp_path: Path) -> None:
    from apex_db.crud import questions
    from apex_db.models import Question

    db = Database(tmp_path / "d.db")
    db.initialize()
    db.set_user_version(1)
    qid = questions.create(db, Question(content="保留我", answer=""))

    def _v2(conn: sqlite3.Connection) -> None:
        conn.execute("ALTER TABLE questions ADD COLUMN note TEXT DEFAULT ''")

    migrate(db, target_version=2, migrations=[(2, _v2)])
    # 升级后旧数据仍在
    assert questions.require(db, qid).content == "保留我"
    db.close()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    db = Database(tmp_path / "f.db")
    db.initialize()
    db.set_user_version(1)

    def _bad(conn: sqlite3.Connection) -> None:
        conn.execute("CREATE TABLE good (id INTEGER PRIMARY KEY)")
        conn.execute("THIS IS NOT SQL")  # 触发失败

    with pytest.raises(MigrationError):
        migrate(db, target_version=2, migrations=[(2, _bad)])
    # 版本未推进，半截 schema 被回滚
    assert db.get_user_version() == 1
    assert "good" not in db.table_names()
    db.close()


def test_downgrade_rejected(tmp_path: Path) -> None:
    db = Database(tmp_path / "down.db")
    db.initialize()
    db.set_user_version(5)
    with pytest.raises(MigrationError):
        migrate(db, target_version=1)
    db.close()


def test_v4_reclassifies_proof_questions_to_solution(tmp_path: Path) -> None:
    """v4 数据迁移：误标为 fill 的证明/多问大题应重标 solution，纯填空与选择题不动。"""
    from apex_db.crud import questions
    from apex_db.models import Question
    from apex_db.migration import _v4_reclassify_question_types

    db = Database(tmp_path / "v4.db")
    db.initialize()
    proof = questions.create(db, Question(content=r"证明：$\sqrt2$ 是无理数。", answer="",
                                          question_type="fill"))
    multipart = questions.create(db, Question(content="如图，(1) 求证甲；(2) 求乙。", answer="",
                                              question_type="fill"))
    genuine = questions.create(db, Question(content=r"求 $A\cap B$。", answer="{1,2}",
                                            question_type="fill"))
    choice = questions.create(db, Question(content="下列正确的是", answer="B",
                                           question_type="single_choice",
                                           options='[{"key":"A","text":"x"}]'))

    with db.transaction() as conn:
        _v4_reclassify_question_types(conn)

    assert questions.require(db, proof).question_type == "solution"
    assert questions.require(db, multipart).question_type == "solution"
    assert questions.require(db, genuine).question_type == "fill"        # 纯填空不动
    assert questions.require(db, choice).question_type == "single_choice"  # 选择题不动
    db.close()
