"""批量操作：添加/更新/删除/打标签，带进度回调与失败隔离。"""

from __future__ import annotations

from typing import Callable

from apex_db import Database
from apex_db.models import Question
from apex_tags import TagManager

from . import crud
from .models import BatchResult

ProgressCallback = Callable[[int, str], None]


def _progress(cb: ProgressCallback | None, done: int, total: int, msg: str) -> None:
    if cb and total:
        cb(int(done / total * 100), msg)


def batch_add(
    db: Database,
    questions: list[Question],
    *,
    init_memory: bool = True,
    check_duplicate: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> BatchResult:
    """批量添加题目。失败的单独记录，不影响整体。

    Returns:
        :class:`BatchResult`（succeeded 为新 id 列表）。
    """
    result = BatchResult()
    total = len(questions)
    for i, q in enumerate(questions):
        try:
            qid = crud.add_question(
                db, q, init_memory=init_memory, check_duplicate=check_duplicate
            )
            result.succeeded.append(qid)
        except Exception as exc:  # noqa: BLE001
            result.failed.append((i, str(exc)))
        _progress(progress_callback, i + 1, total, f"已添加 {i + 1}/{total}")
    return result


def batch_update(
    db: Database,
    question_ids: list[int],
    *,
    progress_callback: ProgressCallback | None = None,
    **changes: object,
) -> BatchResult:
    """批量更新相同字段。"""
    result = BatchResult()
    total = len(question_ids)
    for i, qid in enumerate(question_ids):
        try:
            if crud.update_question(db, qid, **changes):
                result.succeeded.append(qid)
            else:
                result.failed.append((qid, "未更新（字段无变化或题目不存在）"))
        except Exception as exc:  # noqa: BLE001
            result.failed.append((qid, str(exc)))
        _progress(progress_callback, i + 1, total, f"已更新 {i + 1}/{total}")
    return result


def batch_delete(
    db: Database,
    question_ids: list[int],
    *,
    soft_delete: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> BatchResult:
    """批量删除。"""
    result = BatchResult()
    total = len(question_ids)
    for i, qid in enumerate(question_ids):
        try:
            if crud.delete_question(db, qid, soft_delete=soft_delete):
                result.succeeded.append(qid)
            else:
                result.failed.append((qid, "删除失败"))
        except Exception as exc:  # noqa: BLE001
            result.failed.append((qid, str(exc)))
        _progress(progress_callback, i + 1, total, f"已删除 {i + 1}/{total}")
    return result


def batch_tag(
    db: Database,
    question_ids: list[int],
    tag_ids: list[int],
    *,
    progress_callback: ProgressCallback | None = None,
) -> BatchResult:
    """批量给题目打标签。"""
    mgr = TagManager(db)
    result = BatchResult()
    total = len(question_ids)
    for i, qid in enumerate(question_ids):
        try:
            for tid in tag_ids:
                mgr.add_tag_to_question(qid, tid)
            result.succeeded.append(qid)
        except Exception as exc:  # noqa: BLE001
            result.failed.append((qid, str(exc)))
        _progress(progress_callback, i + 1, total, f"已打标签 {i + 1}/{total}")
    return result


def batch_classify(
    db: Database,
    question_ids: list[int] | None = None,
    *,
    apply: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> BatchResult:
    """批量自动归类（委托 apex-classifier）。

    Returns:
        :class:`BatchResult`（succeeded 为已归类题 id）。
    """
    result = BatchResult()
    try:
        from apex_classifier import batch_classify as _classify
    except ImportError as exc:  # pragma: no cover
        result.failed.append((-1, f"apex-classifier 不可用：{exc}"))
        return result

    items = _classify(db, question_ids, apply=apply, progress_callback=progress_callback)
    for item in items:
        if item.result.classification.category:
            result.succeeded.append(item.question_id)
        else:
            result.failed.append((item.question_id, "无法确定分类"))
    return result
