"""apex-io 各格式读写测试。"""

from __future__ import annotations

from typing import Any

import pytest

from apex_io.exceptions import DecryptError, ImportError_, OptionalDependencyError
from apex_io.formats import anki, apex, excel, json_fmt, markdown, quizlet


class TestApexFormat:
    def test_roundtrip_plain(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "out.apex"
        apex.export_apex(sample_questions, p, exported_at="2026-06-22T00:00:00")
        loaded = apex.import_apex(p)
        assert len(loaded) == 2
        assert loaded[0]["content"] == sample_questions[0]["content"]

    def test_roundtrip_encrypted(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "enc.apex"
        apex.export_apex(sample_questions, p, exported_at="t", encrypt=True)
        # 文件里看不到明文题面。
        assert "log2" not in p.read_text(encoding="utf-8")
        loaded = apex.import_apex(p)
        assert loaded[0]["content"] == sample_questions[0]["content"]

    def test_bad_file(self, tmp_path) -> None:
        p = tmp_path / "bad.apex"
        p.write_text("not json", encoding="utf-8")
        with pytest.raises(ImportError_):
            apex.import_apex(p)

    def test_wrong_format(self, tmp_path) -> None:
        p = tmp_path / "x.apex"
        p.write_text('{"format": "other"}', encoding="utf-8")
        with pytest.raises(ImportError_):
            apex.import_apex(p)

    def test_corrupt_encrypted(self, tmp_path) -> None:
        p = tmp_path / "c.apex"
        p.write_text('{"format": "apex", "encrypted": true, "payload": "garbage"}', encoding="utf-8")
        with pytest.raises(DecryptError):
            apex.import_apex(p)


class TestJsonFormat:
    def test_roundtrip(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "out.json"
        json_fmt.export_json(sample_questions, p, exported_at="t")
        assert len(json_fmt.parse_json(p)) == 2

    def test_parse_bare_array(self, tmp_path) -> None:
        p = tmp_path / "arr.json"
        p.write_text('[{"content": "题1"}, {"content": ""}]', encoding="utf-8")
        # 空题面被过滤。
        assert len(json_fmt.parse_json(p)) == 1

    def test_parse_invalid(self, tmp_path) -> None:
        p = tmp_path / "bad.json"
        p.write_text("{not json", encoding="utf-8")
        with pytest.raises(ImportError_):
            json_fmt.parse_json(p)


class TestMarkdownFormat:
    def test_export(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "out.md"
        markdown.export_markdown(sample_questions, p)
        text = p.read_text(encoding="utf-8")
        assert "## 题目 1" in text and "### 答案" in text and "换元法" in text

    def test_parse(self, tmp_path) -> None:
        md = "## 题目\n求导数\n\n## 答案\n2x\n"
        p = tmp_path / "in.md"
        p.write_text(md, encoding="utf-8")
        parsed = markdown.parse_markdown_file(p)
        assert isinstance(parsed, list)


class TestExcelCsvFormat:
    def test_csv_roundtrip(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "out.csv"
        excel.export_csv(sample_questions, p)
        parsed = excel.parse_csv(p)
        assert len(parsed) == 2
        assert parsed[0]["content"] == sample_questions[0]["content"]
        assert parsed[0]["knowledge"][0]["name"] == "定义域"

    def test_csv_skips_empty(self, tmp_path) -> None:
        p = tmp_path / "x.csv"
        p.write_text("content,answer\n,empty\n题1,a\n", encoding="utf-8-sig")
        assert len(excel.parse_csv(p)) == 1

    def test_csv_bad_difficulty(self, tmp_path) -> None:
        p = tmp_path / "d.csv"
        p.write_text("content,difficulty\n题,abc\n", encoding="utf-8-sig")
        assert excel.parse_csv(p)[0]["difficulty"] == 0.5

    def test_excel_requires_openpyxl(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        # 环境未装 openpyxl → 抛 OptionalDependencyError。
        pytest.importorskip  # noqa: B018
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            with pytest.raises(OptionalDependencyError):
                excel.export_excel(sample_questions, tmp_path / "x.xlsx")
        else:  # pragma: no cover - 装了 openpyxl 时
            size = excel.export_excel(sample_questions, tmp_path / "x.xlsx")
            assert size > 0


class TestAnkiQuizlet:
    def test_anki_tsv(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "anki.txt"
        anki.export_anki(sample_questions, p)
        text = p.read_text(encoding="utf-8")
        assert "#separator:tab" in text
        # front\tback\ttags
        line = [ln for ln in text.splitlines() if ln.startswith("求 y=log2")][0]
        assert line.count("\t") == 2 and "定义域" in line

    def test_anki_escapes_newlines(self, tmp_path) -> None:
        p = tmp_path / "a.txt"
        anki.export_anki([{"content": "行1\n行2", "answer": "a"}], p)
        assert "<br>" in p.read_text(encoding="utf-8")

    def test_quizlet_tsv(self, tmp_path, sample_questions: list[dict[str, Any]]) -> None:
        p = tmp_path / "q.txt"
        quizlet.export_quizlet(sample_questions, p)
        lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln]
        assert len(lines) == 2 and lines[0].count("\t") == 1

    def test_quizlet_empty_answer(self, tmp_path) -> None:
        p = tmp_path / "q2.txt"
        quizlet.export_quizlet([{"content": "题", "answer": ""}], p)
        assert "（见解析）" in p.read_text(encoding="utf-8")
