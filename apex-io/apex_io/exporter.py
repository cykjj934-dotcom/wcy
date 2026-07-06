"""导出器：按范围选题、按内容序列化、分发到各格式。"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database
from apex_db.crud import _engine as E
from apex_db.crud import questions as questions_crud
from apex_db.models import Question
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .exceptions import UnsupportedFormatError
from .formats import anki, apex, excel, json_fmt, markdown, quizlet
from .models import ExportContent, ExportFormat, ExportResult, ExportScope
from .serialize import serialize_question

_logger = get_logger("apex.io")


class Exporter:
    """题库导出器。"""

    def __init__(self, db: Database) -> None:
        """
        Args:
            db: 数据库。
        """
        self.db = db

    def select_questions(self, scope: ExportScope) -> list[Question]:
        """按范围筛选题目。

        Args:
            scope: 导出范围。

        Returns:
            匹配的题目列表（按 id）。
        """
        if scope.question_ids is not None:
            return [q for q in (questions_crud.get(self.db, qid) for qid in scope.question_ids)
                    if q is not None]

        clauses: list[str] = []
        params: list[object] = []
        if scope.category:
            clauses.append("category = ?")
            params.append(scope.category)
        if scope.min_difficulty is not None:
            clauses.append("difficulty >= ?")
            params.append(scope.min_difficulty)
        if scope.max_difficulty is not None:
            clauses.append("difficulty <= ?")
            params.append(scope.max_difficulty)
        if scope.premium_only:
            clauses.append("is_premium = 1")
        if scope.tag_id is not None:
            clauses.append("id IN (SELECT question_id FROM question_knowledge WHERE knowledge_id = ?)")
            params.append(scope.tag_id)
        if scope.mistakes_only:
            clauses.append("id IN (SELECT DISTINCT question_id FROM attempts WHERE is_correct = 0)")

        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.query_all(f"SELECT id FROM questions{where} ORDER BY id", tuple(params))
        return [q for q in (questions_crud.get(self.db, int(r["id"])) for r in rows)
                if q is not None]

    def export(
        self,
        fmt: ExportFormat,
        path: Path | str,
        *,
        scope: ExportScope | None = None,
        content: ExportContent | None = None,
        encrypt: bool = False,
        key: bytes | None = None,
    ) -> ExportResult:
        """导出题库到文件。

        Args:
            fmt: 导出格式。
            path: 输出路径。
            scope: 导出范围；缺省全部。
            content: 导出内容；缺省含答案/解法/知识点/标签。
            encrypt: 仅 APEX 格式有效，是否加密。
            key: 加密密钥。

        Returns:
            :class:`ExportResult`。

        Raises:
            UnsupportedFormatError: 不支持的格式。
        """
        scope = scope or ExportScope(all=True)
        content = content or ExportContent()
        questions = self.select_questions(scope)
        serialized = [serialize_question(self.db, q, content) for q in questions]
        now = E.now_iso()
        p = Path(path)

        if fmt is ExportFormat.APEX:
            size = apex.export_apex(serialized, p, exported_at=now, encrypt=encrypt, key=key)
        elif fmt is ExportFormat.JSON:
            size = json_fmt.export_json(serialized, p, exported_at=now)
        elif fmt is ExportFormat.MARKDOWN:
            size = markdown.export_markdown(serialized, p)
        elif fmt is ExportFormat.CSV:
            size = excel.export_csv(serialized, p)
        elif fmt is ExportFormat.EXCEL:
            size = excel.export_excel(serialized, p)
        elif fmt is ExportFormat.ANKI:
            size = anki.export_anki(serialized, p)
        elif fmt is ExportFormat.QUIZLET:
            size = quizlet.export_quizlet(serialized, p)
        else:  # pragma: no cover - 枚举已穷举
            raise UnsupportedFormatError(f"不支持的导出格式：{fmt}")

        _logger.info("导出 %d 道题到 %s（%s）", len(questions), p, fmt.value)
        return ExportResult(
            format=fmt, path=str(p), question_count=len(questions),
            size_bytes=size, encrypted=encrypt and fmt is ExportFormat.APEX,
        )

    def submit_export_job(
        self,
        fmt: ExportFormat,
        path: Path | str,
        *,
        scope: ExportScope | None = None,
        content: ExportContent | None = None,
    ) -> str:
        """把导出提交到 apex-jobqueue 异步执行，返回 job_id。"""

        def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
            if progress_callback:
                progress_callback(20, "选题并序列化...")
            result = self.export(fmt, path, scope=scope, content=content)
            if progress_callback:
                progress_callback(100, "完成")
            return {"path": result.path, "count": result.question_count, "size": result.size_bytes}

        return submit_job("io_export", _task)
