"""批量导入、历史与回滚测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_import import (
    ImportHistory,
    ImportRecordNotFoundError,
    commit_preview,
    import_batch,
    import_raw_questions,
    preview_import,
)
from apex_import.models import RawQuestion


def test_import_batch_markdown(db: Database, md_file: Path) -> None:
    result = import_batch(db, [md_file])
    assert result.success_count == 1
    assert result.fail_count == 0
    # 题目真的入库了
    q = questions_crud.require(db, result.imported_ids[0])
    assert "单调区间" in q.content
    assert q.category == "函数"


def test_import_batch_text(db: Database, txt_file: Path) -> None:
    result = import_batch(db, [txt_file])
    assert result.success_count == 3


def test_import_batch_progress(db: Database, txt_file: Path) -> None:
    progress: list[int] = []
    import_batch(db, [txt_file], progress_callback=lambda p, t: progress.append(p))
    assert progress and progress[-1] == 100


def test_import_dedup(db: Database) -> None:
    raws = [
        RawQuestion(content="完全相同的题目内容用于查重", index=1),
        RawQuestion(content="完全相同的题目内容用于查重", index=2),
    ]
    result = import_raw_questions(db, raws, dedup=True)
    assert result.success_count == 1
    assert result.duplicate_count == 1


def test_import_invalid_question(db: Database) -> None:
    raws = [RawQuestion(content="x", index=1)]  # 太短，无效
    result = import_raw_questions(db, raws)
    assert result.fail_count == 1
    assert "无效" in result.error_report()


def test_import_skips_placeholder_question(db: Database) -> None:
    # 占位假题（套话模板 + 占位答案）应被拦下，真实题正常入库。
    raws = [
        RawQuestion(
            content="第 9 题：关于 随机事件的概率 专题的随堂经典训练题。请分析题目并给出解答过程。",
            answer="答案_9", index=9,
        ),
        RawQuestion(content="求函数 f(x)=x^2 的导数。", answer="2x", index=10),
    ]
    result = import_raw_questions(db, raws)
    assert result.success_count == 1
    assert result.fail_count == 1
    assert "占位假题" in result.error_report()
    assert questions_crud.count_all(db) == 1


def test_error_report(db: Database) -> None:
    raws = [
        RawQuestion(content="有效题目内容一", index=1),
        RawQuestion(content="ab", index=2),  # 无效
    ]
    result = import_raw_questions(db, raws)
    report = result.error_report()
    assert "成功 1" in report
    assert "失败 1" in report


def test_import_creates_solution(db: Database) -> None:
    from apex_db.crud import solutions as sc

    raws = [RawQuestion(content="带解析的题目内容", solution="详细解析步骤", index=1)]
    result = import_raw_questions(db, raws)
    qid = result.imported_ids[0]
    sols = sc.list_for_question(db, qid)
    assert len(sols) == 1
    assert "详细解析" in sols[0].content


def test_import_attaches_tags(db: Database) -> None:
    from apex_tags import TagManager

    raws = [RawQuestion(content="带标签的题目内容", tags=["经典题", "压轴题"], index=1)]
    result = import_raw_questions(db, raws)
    tags = TagManager(db).get_question_tags(result.imported_ids[0])
    assert {t.name for t in tags} == {"经典题", "压轴题"}


def test_commit_preview(db: Database, md_file: Path) -> None:
    preview = preview_import(md_file)
    # 模拟编辑：调整难度
    preview.questions[0].difficulty = 0.8
    result = commit_preview(db, preview)
    assert result.success_count == 1
    assert questions_crud.require(db, result.imported_ids[0]).difficulty == 0.8


def test_import_history_and_rollback(db: Database, txt_file: Path) -> None:
    result = import_batch(db, [txt_file])
    assert result.import_record_id
    history = ImportHistory(db)
    records = history.list_records()
    assert len(records) == 1
    assert records[0].count == 3
    # 回滚：删除导入的题
    deleted = history.rollback(result.import_record_id)
    assert deleted == 3
    assert questions_crud.count_all(db) == 0
    # 记录已移除
    assert history.list_records() == []


def test_rollback_missing_record(db: Database) -> None:
    with pytest.raises(ImportRecordNotFoundError):
        ImportHistory(db).rollback("nonexistent")


def test_import_batch_bad_file(db: Database, tmp_path: Path) -> None:
    result = import_batch(db, [tmp_path / "missing.md"])
    assert result.fail_count == 1
    assert result.failures[0].reason.value == "格式错误"
