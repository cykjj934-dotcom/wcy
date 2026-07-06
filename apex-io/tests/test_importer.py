"""apex-io 导入器 + 冲突处理测试。"""

from __future__ import annotations

import time
from typing import Any

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud

from apex_io import (
    ConflictStrategy,
    Exporter,
    ExportFormat,
    Importer,
    UnsupportedFormatError,
    detect_format,
    find_conflict,
)
from apex_io.models import ImportFormat


class TestDetectFormat:
    def test_known(self) -> None:
        assert detect_format("a.apex") is ImportFormat.APEX
        assert detect_format("a.json") is ImportFormat.JSON
        assert detect_format("a.md") is ImportFormat.MARKDOWN
        assert detect_format("a.docx") is ImportFormat.WORD
        assert detect_format("a.txt") is ImportFormat.TEXT
        assert detect_format("a.csv") is ImportFormat.CSV

    def test_unknown(self) -> None:
        with pytest.raises(UnsupportedFormatError):
            detect_format("a.pdf")


class TestConflictDetection:
    def test_find_existing(self, io_db: Database) -> None:
        assert find_conflict(io_db, "二次函数最值") == io_db._ids["q2"]

    def test_normalized_match(self, io_db: Database) -> None:
        # 空白差异也算冲突。
        assert find_conflict(io_db, "二次函数 最值") == io_db._ids["q2"]

    def test_no_conflict(self, io_db: Database) -> None:
        assert find_conflict(io_db, "全新题目") is None

    def test_empty(self, io_db: Database) -> None:
        assert find_conflict(io_db, "") is None


class TestImportQuestions:
    def test_import_new(self, fresh_db: Database, sample_questions: list[dict[str, Any]]) -> None:
        result = Importer(fresh_db).import_questions(sample_questions)
        assert len(result.imported_ids) == 2
        assert questions_crud.count_all(fresh_db) == 2

    def test_restores_related(self, fresh_db: Database, sample_questions) -> None:
        Importer(fresh_db).import_questions(sample_questions)
        from apex_db.crud import solutions as sc

        qid = find_conflict(fresh_db, sample_questions[0]["content"])
        assert sc.list_for_question(fresh_db, qid)  # 解法被恢复

    def test_skip_empty(self, fresh_db: Database) -> None:
        result = Importer(fresh_db).import_questions([{"content": "  "}])
        assert result.errors and not result.imported_ids

    def test_conflict_skip(self, io_db: Database) -> None:
        result = Importer(io_db).import_questions(
            [{"content": "二次函数最值", "answer": "x"}], strategy=ConflictStrategy.SKIP)
        assert result.skipped == 1 and not result.imported_ids

    def test_conflict_overwrite(self, io_db: Database) -> None:
        before = io_db._ids["q2"]
        result = Importer(io_db).import_questions(
            [{"content": "二次函数最值", "answer": "新答案"}], strategy=ConflictStrategy.OVERWRITE)
        assert result.overwritten == 1
        assert questions_crud.get(io_db, before) is None  # 旧题被删

    def test_conflict_merge(self, io_db: Database) -> None:
        result = Importer(io_db).import_questions(
            [{"content": "二次函数最值", "answer": "x"}], strategy=ConflictStrategy.MERGE)
        assert result.merged == 1
        assert questions_crud.count_all(io_db) == 3  # 保留两者

    def test_conflict_rename(self, io_db: Database) -> None:
        result = Importer(io_db).import_questions(
            [{"content": "二次函数最值", "answer": "x"}], strategy=ConflictStrategy.RENAME)
        assert result.renamed == 1
        new = questions_crud.get(io_db, result.imported_ids[0])
        assert "导入副本" in new.content

    def test_no_dedup(self, io_db: Database) -> None:
        # 关闭去重 → 直接新增即使重复。
        result = Importer(io_db).import_questions(
            [{"content": "二次函数最值", "answer": "x"}], auto_dedup=False)
        assert len(result.imported_ids) == 1
        assert questions_crud.count_all(io_db) == 3

    def test_classifier_hook(self, fresh_db: Database) -> None:
        def classify(d: dict[str, Any]) -> dict[str, Any]:
            d["category"] = "已归类"
            return d

        Importer(fresh_db).import_questions([{"content": "新题"}], classifier=classify)
        q = questions_crud.require(fresh_db, find_conflict(fresh_db, "新题"))
        assert q.category == "已归类"


class TestImportFileRoundtrip:
    def test_roundtrip(self, io_db: Database, fresh_db: Database, tmp_path) -> None:
        Exporter(io_db).export(ExportFormat.APEX, tmp_path / "b.apex")
        result = Importer(fresh_db).import_file(tmp_path / "b.apex")
        assert len(result.imported_ids) == 2

    def test_preview(self, io_db: Database, tmp_path) -> None:
        Exporter(io_db).export(ExportFormat.JSON, tmp_path / "b.json")
        # 预览导入到同一个库 → 全部冲突。
        preview = Importer(io_db).preview(tmp_path / "b.json")
        assert preview.total == 2 and preview.conflict_count == 2 and preview.new_count == 0

    def test_preview_fresh(self, io_db: Database, fresh_db: Database, tmp_path) -> None:
        Exporter(io_db).export(ExportFormat.JSON, tmp_path / "b.json")
        preview = Importer(fresh_db).preview(tmp_path / "b.json")
        assert preview.conflict_count == 0 and preview.new_count == 2

    def test_csv_roundtrip(self, io_db: Database, fresh_db: Database, tmp_path) -> None:
        Exporter(io_db).export(ExportFormat.CSV, tmp_path / "b.csv")
        result = Importer(fresh_db).import_file(tmp_path / "b.csv")
        assert len(result.imported_ids) == 2

    def test_full_content_restores_attempts(self, io_db: Database, fresh_db: Database, tmp_path) -> None:
        from apex_db.crud import attempts as ac

        from apex_io import ExportContent
        Exporter(io_db).export(ExportFormat.APEX, tmp_path / "f.apex", content=ExportContent.full())
        Importer(fresh_db).import_file(tmp_path / "f.apex")
        qid = find_conflict(fresh_db, "二次函数最值")
        assert any(not a.is_correct for a in ac.list_for_question(fresh_db, qid))

    def test_text_import(self, fresh_db: Database, tmp_path) -> None:
        p = tmp_path / "in.txt"
        p.write_text("1. 求 x 的值\n答案：3\n2. 化简表达式\n答案：x\n", encoding="utf-8")
        result = Importer(fresh_db).import_file(tmp_path / "in.txt")
        assert isinstance(result.imported_ids, list)

    def test_word_import(self, fresh_db: Database, tmp_path) -> None:
        docx = pytest.importorskip("docx")  # python-docx
        doc = docx.Document()
        doc.add_paragraph("1. 求函数定义域")
        doc.add_paragraph("答案：x>0")
        path = tmp_path / "in.docx"
        doc.save(path)
        result = Importer(fresh_db).import_file(path)
        assert isinstance(result.imported_ids, list)

    def test_submit_import_job(self, io_db: Database, fresh_db: Database, tmp_path, job_manager) -> None:
        Exporter(io_db).export(ExportFormat.JSON, tmp_path / "b.json")
        job_id = Importer(fresh_db).submit_import_job(tmp_path / "b.json")
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job.status.value == "completed" and job.result_data["imported"] == 2
