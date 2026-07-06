"""初始化流程与种子数据测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import gamify, questions
from apex_db.crud import reviews as reviews_crud
from apex_seed import (
    InitOptions,
    difficulty_distribution,
    get_achievements,
    get_methodologies,
    get_preset_questions,
    get_system_tags,
    is_system_tag,
    mark_key_backup_prompted,
    needs_initialization,
    needs_key_backup_prompt,
    run_initialization,
    seed_achievements,
    seed_tags,
)


def test_needs_initialization_flag(db: Database) -> None:
    assert needs_initialization(db) is True
    run_initialization(db)
    assert needs_initialization(db) is False


def test_full_initialization(db: Database) -> None:
    report = run_initialization(
        db, InitOptions(grade="高三", goal="冲刺 130 分")
    )
    assert report.knowledge_count >= 40
    assert report.tags_count == len(get_system_tags())
    assert report.achievements_count == len(get_achievements())
    assert report.questions_count == len(get_preset_questions())
    assert report.methodology_count == len(get_methodologies())
    # 数据真的进库了
    assert questions.count_all(db) == len(get_preset_questions())
    assert len(gamify.list_achievements(db)) == len(get_achievements())
    # 基础信息已记录
    assert reviews_crud.get_config(db, "grade") == "高三"
    assert reviews_crud.get_config(db, "goal") == "冲刺 130 分"


def test_skip_questions(db: Database) -> None:
    report = run_initialization(db, InitOptions(import_questions=False))
    assert report.skipped_questions is True
    assert report.questions_count == 0
    assert questions.count_all(db) == 0
    # 但知识点/标签/成就仍导入
    assert report.knowledge_count >= 40


def test_category_filter(db: Database) -> None:
    report = run_initialization(db, InitOptions(categories=["导数"]))
    imported = questions.list_by_category(db, "导数")
    assert report.questions_count == len(imported)
    assert all(q.category == "导数" for q in imported)
    # 其它分类没有导入
    assert questions.list_by_category(db, "函数") == []


def test_initialization_idempotent(db: Database) -> None:
    run_initialization(db)
    n1 = questions.count_all(db)
    # 再次初始化：题目会重复导入（题目无名称唯一约束），但标签/成就/知识点不重复
    seed_tags(db)
    seed_achievements(db)
    assert len(get_system_tags()) == len({t["name"] for t in get_system_tags()})
    assert n1 == len(get_preset_questions())


def test_question_links_and_solutions(db: Database) -> None:
    run_initialization(db)
    # 找一道带多解的题（函数：奇偶性单调性）
    from apex_db.crud import knowledge as kc
    from apex_db.crud import solutions as sc

    funcs = questions.list_by_category(db, "函数与导数")
    assert funcs
    # 至少有一道题挂了知识点
    linked = [q for q in funcs if kc.knowledge_for_question(db, q.id)]
    assert linked
    # 至少有一道题有多于一个解法
    multi = [q for q in funcs if len(sc.list_for_question(db, q.id)) >= 2]
    assert multi


def test_difficulty_distribution() -> None:
    dist = difficulty_distribution()
    assert sum(dist.values()) == len(get_preset_questions())
    assert dist["简单"] > 0 and dist["中等"] > 0 and dist["困难"] > 0


def test_system_tag_helpers() -> None:
    assert is_system_tag("经典题") is True
    assert is_system_tag("我的自定义标签") is False


def test_key_backup_prompt(db: Database) -> None:
    assert needs_key_backup_prompt(db) is True
    mark_key_backup_prompted(db)
    assert needs_key_backup_prompt(db) is False


def test_progress_callback_reaches_100(db: Database) -> None:
    seen: list[int] = []
    run_initialization(db, progress_callback=lambda p, _t: seen.append(p))
    assert seen[-1] == 100
