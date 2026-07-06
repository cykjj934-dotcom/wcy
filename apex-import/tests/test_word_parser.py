"""Word 解析与预览测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_import import (
    ParseError,
    UnsupportedFormatError,
    detect_format,
    extract_docx_text,
    parse_file,
    parse_word_doc,
    preview_import,
)


def test_parse_word_doc(docx_file: Path) -> None:
    qs = parse_word_doc(docx_file)
    assert len(qs) == 3
    assert "导数" in qs[0].content
    assert qs[1].answer == "B"  # 选择题


def test_extract_docx_text(docx_file: Path) -> None:
    text = extract_docx_text(docx_file)
    assert "求函数" in text


def test_word_unsupported_format(tmp_path: Path) -> None:
    bad = tmp_path / "x.txt"
    bad.write_text("hi", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError):
        extract_docx_text(bad)


def test_detect_format(tmp_path: Path) -> None:
    assert detect_format("a.docx") == "word"
    assert detect_format("a.md") == "markdown"
    assert detect_format("a.markdown") == "markdown"
    assert detect_format("a.txt") == "text"


def test_parse_file_dispatch(md_file: Path, txt_file: Path, docx_file: Path) -> None:
    assert len(parse_file(md_file)) == 1
    assert len(parse_file(txt_file)) == 3
    assert len(parse_file(docx_file)) == 3


def test_parse_file_missing() -> None:
    with pytest.raises(ParseError):
        parse_file("/nonexistent/path.md")


def test_preview_import(md_file: Path) -> None:
    preview = preview_import(md_file)
    assert preview.count == 1
    assert preview.valid_count == 1
    assert preview.questions[0].category == "函数"
