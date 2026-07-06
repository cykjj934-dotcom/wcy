"""批量导入：解析 → 去重 → 入库 → 历史记录，带进度与错误报告。"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from apex_db import Database
from apex_db.models import Question, Solution
from apex_library import DuplicateQuestionError, add_question
from apex_logger import get_logger

from .history import ImportHistory
from .models import (
    FailReason,
    ImportFailure,
    ImportPreview,
    ImportResult,
    RawQuestion,
    looks_like_placeholder,
)
from .preview import parse_file

_logger = get_logger("apex.import")

ProgressCallback = Callable[[int, str], None]


def _to_question(raw: RawQuestion) -> Question:
    content = raw.content
    if raw.options:
        content = content + "\n" + "\n".join(raw.options)
    return Question(
        content=content,
        answer=raw.answer,
        category=raw.category,
        sub_category=raw.sub_category,
        difficulty=raw.difficulty,
        source=raw.source or "imported",
    )


def import_raw_questions(
    db: Database,
    raws: list[RawQuestion],
    *,
    filename: str = "",
    dedup: bool = True,
    record_history: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> ImportResult:
    """把解析出的题目导入数据库（去重 + 失败隔离 + 历史记录）。

    Args:
        db: 数据库。
        raws: 解析出的题目。
        filename: 来源文件名（历史用）。
        dedup: 是否去重。
        record_history: 是否记录导入历史（用于回滚）。
        progress_callback: 进度回调。

    Returns:
        :class:`ImportResult`。
    """
    result = ImportResult()
    total = len(raws)
    from apex_db.crud import solutions as solutions_crud

    for i, raw in enumerate(raws):
        if not raw.is_valid:
            detail = (
                "占位假题（套话模板/占位答案，非真实题目）"
                if looks_like_placeholder(raw.content, raw.answer)
                else "题干为空或过短"
            )
            result.failures.append(ImportFailure(
                raw.index or i + 1, raw.content, FailReason.INVALID, detail
            ))
        else:
            try:
                qid = add_question(
                    db, _to_question(raw), check_duplicate=dedup, duplicate_threshold=0.9
                )
                if raw.solution:
                    solutions_crud.create(db, Solution(
                        question_id=qid, method_name="解析", content=raw.solution
                    ))
                _attach_tags(db, qid, raw.tags)
                result.imported_ids.append(qid)
            except DuplicateQuestionError as exc:
                result.duplicates.append(ImportFailure(
                    raw.index or i + 1, raw.content, FailReason.DUPLICATE, str(exc).split("\n")[0]
                ))
            except Exception as exc:  # noqa: BLE001
                result.failures.append(ImportFailure(
                    raw.index or i + 1, raw.content, FailReason.PARSE, str(exc)
                ))
        if progress_callback and total:
            progress_callback(int((i + 1) / total * 100), f"已导入 {i + 1}/{total}")

    if record_history and result.imported_ids:
        rec = ImportHistory(db).record(filename or "(批量)", result.imported_ids)
        result.import_record_id = rec.record_id
    return result


def _attach_tags(db: Database, qid: int, tag_names: list[str]) -> None:
    if not tag_names:
        return
    try:
        from apex_tags import TagManager

        mgr = TagManager(db)
        for name in tag_names:
            tag = mgr.find_by_name(name) or mgr.create_tag(name)
            mgr.add_tag_to_question(qid, tag.id)
    except Exception as exc:  # noqa: BLE001 - 标签失败不应阻断导入
        _logger.warning("附加标签失败：%s", exc)


def import_batch(
    db: Database,
    file_paths: list[str | Path],
    *,
    dedup: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> ImportResult:
    """批量导入多个文件。

    每个文件单独解析；解析失败的文件计入失败，不影响其它文件。

    Args:
        db: 数据库。
        file_paths: 文件路径列表（.docx/.md/.txt）。
        dedup: 是否去重。
        progress_callback: 进度回调。

    Returns:
        合并的 :class:`ImportResult`。

    Examples:
        >>> # import_batch(db, ["a.md", "b.docx"])
        >>> True
        True
    """
    all_raws: list[RawQuestion] = []
    combined = ImportResult()
    for path in file_paths:
        try:
            all_raws.extend(parse_file(path))
        except Exception as exc:  # noqa: BLE001
            combined.failures.append(ImportFailure(
                0, str(path), FailReason.FORMAT, str(exc)
            ))
    filename = ", ".join(Path(p).name for p in file_paths)
    parsed = import_raw_questions(
        db, all_raws, filename=filename, dedup=dedup, progress_callback=progress_callback
    )
    combined.imported_ids.extend(parsed.imported_ids)
    combined.failures.extend(parsed.failures)
    combined.duplicates.extend(parsed.duplicates)
    combined.import_record_id = parsed.import_record_id
    return combined


def commit_preview(
    db: Database, preview: ImportPreview, *, dedup: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> ImportResult:
    """把（可能已编辑的）预览正式导入。"""
    return import_raw_questions(
        db, preview.questions, filename=Path(preview.file_path).name,
        dedup=dedup, progress_callback=progress_callback,
    )
