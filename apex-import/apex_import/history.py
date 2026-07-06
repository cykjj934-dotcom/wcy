"""导入历史与回滚（基于 system_config 存储）。"""

from __future__ import annotations

import json
import uuid
from datetime import datetime

from apex_db import Database
from apex_db.crud import reviews as reviews_crud

from .exceptions import ImportRecordNotFoundError
from .models import ImportRecord

_HISTORY_KEY = "import:history"


class ImportHistory:
    """导入历史管理器。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    def _load(self) -> list[dict]:
        raw = reviews_crud.get_config(self._db, _HISTORY_KEY, "[]")
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, TypeError):
            return []

    def _save(self, records: list[dict]) -> None:
        reviews_crud.set_config(self._db, _HISTORY_KEY, json.dumps(records, ensure_ascii=False))

    def record(
        self, filename: str, question_ids: list[int], *, when: datetime | None = None,
        record_id: str | None = None,
    ) -> ImportRecord:
        """记录一次导入。

        Args:
            filename: 来源文件名。
            question_ids: 本次导入的题目 id。
            when: 导入时间。
            record_id: 指定 id（缺省自动生成）。

        Returns:
            :class:`ImportRecord`。
        """
        rec = ImportRecord(
            record_id=record_id or uuid.uuid4().hex[:12],
            filename=filename,
            imported_at=(when or datetime.now()).isoformat(timespec="seconds"),
            question_ids=list(question_ids),
        )
        records = self._load()
        records.append({
            "record_id": rec.record_id, "filename": rec.filename,
            "imported_at": rec.imported_at, "question_ids": rec.question_ids,
        })
        self._save(records)
        return rec

    def list_records(self) -> list[ImportRecord]:
        """列出全部导入记录（按时间倒序）。"""
        records = [
            ImportRecord(
                record_id=r["record_id"], filename=r["filename"],
                imported_at=r["imported_at"], question_ids=[int(x) for x in r["question_ids"]],
            )
            for r in self._load()
        ]
        records.sort(key=lambda r: r.imported_at, reverse=True)
        return records

    def get_record(self, record_id: str) -> ImportRecord:
        """按 id 获取导入记录。"""
        for r in self.list_records():
            if r.record_id == record_id:
                return r
        raise ImportRecordNotFoundError(f"导入记录不存在：{record_id}。")

    def rollback(self, record_id: str) -> int:
        """回滚某次导入：删除该次导入的所有题目，返回删除数量。

        Raises:
            ImportRecordNotFoundError: 记录不存在。
        """
        from apex_library import delete_question

        rec = self.get_record(record_id)
        deleted = 0
        for qid in rec.question_ids:
            try:
                if delete_question(self._db, qid, soft_delete=False):
                    deleted += 1
            except Exception:  # noqa: BLE001 - 已被删的忽略
                continue
        # 从历史移除该记录。
        records = [r for r in self._load() if r["record_id"] != record_id]
        self._save(records)
        return deleted
