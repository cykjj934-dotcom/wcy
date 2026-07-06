"""好题导出测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_db import Database
from apex_premium import (
    PremiumManager,
    analyze_premium,
    export_analysis_report,
    export_markdown,
    export_word,
    question_markdown,
    save_markdown,
)


def test_question_markdown(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    md = question_markdown(premium_db, ids["q1"])
    assert "经典导数题" in md
    assert "答案" in md


def test_question_markdown_with_analysis(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    analyze_premium(premium_db, ids["q1"])
    md = question_markdown(premium_db, ids["q1"], include_analysis=True)
    assert "深度分析" in md
    assert "解法" in md


def test_export_markdown(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    md = export_markdown(premium_db, [ids["q1"], ids["q3"]], title="我的好题集")
    assert "# 我的好题集" in md
    assert "第 1 题" in md and "第 2 题" in md


def test_save_markdown(premium_db: Database, tmp_path: Path) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    md = export_markdown(premium_db, [ids["q1"]])
    out = save_markdown(md, tmp_path / "premium")
    assert out.exists()
    assert out.suffix == ".md"
    assert "经典导数题" in out.read_text(encoding="utf-8")


def test_export_word(premium_db: Database, tmp_path: Path) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    analyze_premium(premium_db, ids["q1"])
    out = export_word(premium_db, [ids["q1"], ids["q3"]], tmp_path / "好题集")
    assert out.exists()
    assert out.suffix == ".docx"
    # 校验是合法 docx（可被 python-docx 重新打开）
    from docx import Document

    doc = Document(str(out))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "经典导数题" in text


def test_export_word_default_suffix(premium_db: Database, tmp_path: Path) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    out = export_word(premium_db, [ids["q1"]], tmp_path / "noext")
    assert out.suffix == ".docx"


def test_export_analysis_report(premium_db: Database) -> None:
    ids = premium_db._ids  # type: ignore[attr-defined]
    analyze_premium(premium_db, ids["q1"])
    report = export_analysis_report(premium_db, ids["q1"])
    assert "深度分析" in report
