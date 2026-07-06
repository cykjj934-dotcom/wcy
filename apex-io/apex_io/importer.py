"""导入器：解析多格式文件、预览、按冲突策略入库。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from apex_db import Database
from apex_import import parse_text, parse_word_doc
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .conflict import find_conflict, resolve
from .exceptions import UnsupportedFormatError
from .formats import apex, excel, json_fmt, markdown
from .models import (
    ConflictStrategy,
    ImportFormat,
    ImportPreview,
    ImportPreviewItem,
    ImportResult,
)
from .serialize import deserialize_question

_logger = get_logger("apex.io")

# 文件后缀 → 导入格式。
_SUFFIX_FORMAT: dict[str, ImportFormat] = {
    ".apex": ImportFormat.APEX, ".json": ImportFormat.JSON, ".md": ImportFormat.MARKDOWN,
    ".markdown": ImportFormat.MARKDOWN, ".docx": ImportFormat.WORD, ".txt": ImportFormat.TEXT,
    ".csv": ImportFormat.CSV,
}


def detect_format(path: Path | str) -> ImportFormat:
    """按文件后缀推断导入格式。

    Raises:
        UnsupportedFormatError: 无法识别的后缀。
    """
    suffix = Path(path).suffix.lower()
    fmt = _SUFFIX_FORMAT.get(suffix)
    if fmt is None:
        raise UnsupportedFormatError(
            f"无法识别的文件格式：{suffix!r}。"
            "修复建议：使用 .apex/.json/.md/.docx/.txt/.csv，或显式指定 fmt。"
        )
    return fmt


class Importer:
    """题库导入器。"""

    def __init__(self, db: Database) -> None:
        """
        Args:
            db: 数据库。
        """
        self.db = db

    def parse(self, path: Path | str, *, fmt: ImportFormat | None = None,
              key: bytes | None = None) -> list[dict[str, Any]]:
        """解析文件为题目 dict 列表。

        Args:
            path: 文件路径。
            fmt: 显式格式；缺省按后缀推断。
            key: APEX 加密文件的解密密钥。

        Returns:
            题目 dict 列表。
        """
        fmt = fmt or detect_format(path)
        if fmt is ImportFormat.APEX:
            return apex.import_apex(path, key=key)
        if fmt is ImportFormat.JSON:
            return json_fmt.parse_json(path)
        if fmt is ImportFormat.MARKDOWN:
            return markdown.parse_markdown_file(path)
        if fmt is ImportFormat.CSV:
            return excel.parse_csv(path)
        if fmt is ImportFormat.WORD:
            return [_raw_to_dict(rq) for rq in parse_word_doc(path)]
        if fmt is ImportFormat.TEXT:
            text = Path(path).read_text(encoding="utf-8")
            return [_raw_to_dict(rq) for rq in parse_text(text)]
        raise UnsupportedFormatError(f"不支持的导入格式：{fmt}")  # pragma: no cover

    def preview(self, path: Path | str, *, fmt: ImportFormat | None = None,
                key: bytes | None = None) -> ImportPreview:
        """预览导入（不入库），标注每条是否与已有题目冲突。"""
        fmt = fmt or detect_format(path)
        items = self.parse(path, fmt=fmt, key=key)
        preview_items: list[ImportPreviewItem] = []
        for data in items:
            content = str(data.get("content", ""))
            existing = find_conflict(self.db, content)
            preview_items.append(ImportPreviewItem(
                content=content, category=str(data.get("category", "")),
                answer=str(data.get("answer", "")),
                is_conflict=existing is not None, existing_id=existing,
            ))
        return ImportPreview(format=fmt, items=preview_items)

    def import_questions(
        self,
        questions: list[dict[str, Any]],
        *,
        strategy: ConflictStrategy = ConflictStrategy.SKIP,
        auto_dedup: bool = True,
        classifier: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> ImportResult:
        """把一批题目 dict 入库（核心逻辑，所有事务安全）。

        Args:
            questions: 题目 dict 列表。
            strategy: 冲突处理策略。
            auto_dedup: 是否检测并按策略处理冲突。
            classifier: 可选归类回调（导入后自动归类），对每条 data 预处理。

        Returns:
            :class:`ImportResult`。
        """
        result = ImportResult()
        for data in questions:
            if not str(data.get("content", "")).strip():
                result.errors.append("跳过空题面的条目")
                continue
            if classifier is not None:
                try:
                    data = classifier(data)
                except Exception as exc:  # noqa: BLE001 - 归类失败不阻断导入
                    result.errors.append(f"归类失败：{exc}")
            existing = find_conflict(self.db, str(data["content"])) if auto_dedup else None
            if existing is not None:
                action, new_id = resolve(self.db, data, strategy, existing,
                                         create_fn=lambda d: deserialize_question(self.db, d))
                _tally(result, action, new_id)
            else:
                result.imported_ids.append(deserialize_question(self.db, data))
        return result

    def import_file(
        self,
        path: Path | str,
        *,
        fmt: ImportFormat | None = None,
        strategy: ConflictStrategy = ConflictStrategy.SKIP,
        key: bytes | None = None,
        auto_dedup: bool = True,
        classifier: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> ImportResult:
        """解析并导入文件。"""
        questions = self.parse(path, fmt=fmt, key=key)
        result = self.import_questions(
            questions, strategy=strategy, auto_dedup=auto_dedup, classifier=classifier
        )
        _logger.info("从 %s 导入：%s", path, result.to_dict())
        return result

    def submit_import_job(
        self, path: Path | str, *, strategy: ConflictStrategy = ConflictStrategy.SKIP,
        key: bytes | None = None,
    ) -> str:
        """把导入提交到 apex-jobqueue 异步执行，返回 job_id。"""

        def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
            if progress_callback:
                progress_callback(20, "解析与入库...")
            result = self.import_file(path, strategy=strategy, key=key)
            if progress_callback:
                progress_callback(100, "完成")
            return result.to_dict()

        return submit_job("io_import", _task)


def _tally(result: ImportResult, action: str, new_id: int | None) -> None:
    if action == "skipped":
        result.skipped += 1
    elif action == "overwritten":
        result.overwritten += 1
        if new_id is not None:
            result.imported_ids.append(new_id)
    elif action == "merged":
        result.merged += 1
        if new_id is not None:
            result.imported_ids.append(new_id)
    elif action == "renamed":
        result.renamed += 1
        if new_id is not None:
            result.imported_ids.append(new_id)


def _raw_to_dict(rq: Any) -> dict[str, Any]:
    return {
        "content": rq.content, "answer": rq.answer, "category": rq.category,
        "sub_category": rq.sub_category, "difficulty": rq.difficulty, "source": "imported",
        "solutions": ([{"method_name": "解析", "content": rq.solution}] if rq.solution else []),
        "knowledge": [{"name": t, "category": rq.category} for t in getattr(rq, "tags", [])],
    }
