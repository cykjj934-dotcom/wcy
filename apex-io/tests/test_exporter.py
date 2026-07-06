"""apex-io 导出器 + 序列化测试。"""

from __future__ import annotations

import time

from apex_db import Database

from apex_io import (
    Exporter,
    ExportContent,
    ExportFormat,
    ExportScope,
    serialize_question,
)
from apex_db.crud import questions as questions_crud


class TestSelectQuestions:
    def test_all(self, io_db: Database) -> None:
        assert len(Exporter(io_db).select_questions(ExportScope(all=True))) == 2

    def test_by_category(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(all=False, category="函数"))
        assert len(qs) == 2

    def test_premium_only(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(all=False, premium_only=True))
        assert len(qs) == 1 and qs[0].is_premium

    def test_difficulty_range(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(all=False, min_difficulty=0.6))
        assert len(qs) == 1  # 只有 0.7 的题

    def test_mistakes_only(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(all=False, mistakes_only=True))
        assert len(qs) == 1 and qs[0].id == io_db._ids["q2"]

    def test_by_tag(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(all=False, tag_id=io_db._ids["k"]))
        assert len(qs) == 1 and qs[0].id == io_db._ids["q1"]

    def test_explicit_ids(self, io_db: Database) -> None:
        qs = Exporter(io_db).select_questions(ExportScope(question_ids=[io_db._ids["q1"]]))
        assert len(qs) == 1


class TestSerialize:
    def test_full_content(self, io_db: Database) -> None:
        q = questions_crud.require(io_db, io_db._ids["q1"])
        data = serialize_question(io_db, q, ExportContent.full())
        assert data["content"] and data["solutions"] and data["knowledge"]
        assert data["knowledge"][0]["name"] == "定义域"

    def test_minimal_content(self, io_db: Database) -> None:
        q = questions_crud.require(io_db, io_db._ids["q1"])
        data = serialize_question(io_db, q, ExportContent.minimal())
        assert "solutions" not in data and "knowledge" not in data
        assert data["answer"]

    def test_no_answer(self, io_db: Database) -> None:
        q = questions_crud.require(io_db, io_db._ids["q1"])
        data = serialize_question(io_db, q, ExportContent(answer=False))
        assert data["answer"] == ""


class TestExport:
    def test_export_json(self, io_db: Database, tmp_path) -> None:
        result = Exporter(io_db).export(ExportFormat.JSON, tmp_path / "out.json")
        assert result.question_count == 2 and result.size_bytes > 0
        assert (tmp_path / "out.json").exists()

    def test_export_apex_encrypted(self, io_db: Database, tmp_path) -> None:
        result = Exporter(io_db).export(ExportFormat.APEX, tmp_path / "b.apex", encrypt=True)
        assert result.encrypted

    def test_export_all_formats(self, io_db: Database, tmp_path) -> None:
        exp = Exporter(io_db)
        for fmt in (ExportFormat.APEX, ExportFormat.JSON, ExportFormat.MARKDOWN,
                    ExportFormat.CSV, ExportFormat.ANKI, ExportFormat.QUIZLET):
            result = exp.export(fmt, tmp_path / f"x.{fmt.value}")
            assert result.question_count == 2

    def test_export_scoped(self, io_db: Database, tmp_path) -> None:
        result = Exporter(io_db).export(
            ExportFormat.JSON, tmp_path / "p.json",
            scope=ExportScope(all=False, premium_only=True))
        assert result.question_count == 1

    def test_submit_export_job(self, io_db: Database, tmp_path, job_manager) -> None:
        exp = Exporter(io_db)
        job_id = exp.submit_export_job(ExportFormat.JSON, tmp_path / "j.json")
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job.status.value == "completed" and job.result_data["count"] == 2
