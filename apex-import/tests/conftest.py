"""apex-import 测试公共夹具。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

import pytest

# importlib 导入模式下手动把测试目录加入 sys.path，使 import_samples 可被导入。
sys.path.insert(0, str(Path(__file__).parent))

from apex_db import Database, migrate
from import_samples import OFFICIAL_MD, PLAIN_TEXT


@pytest.fixture()
def db() -> Iterator[Database]:
    database = Database(":memory:")
    database.initialize()
    migrate(database)
    yield database
    database.close()


@pytest.fixture()
def md_file(tmp_path: Path) -> Path:
    p = tmp_path / "questions.md"
    p.write_text(OFFICIAL_MD, encoding="utf-8")
    return p


@pytest.fixture()
def txt_file(tmp_path: Path) -> Path:
    p = tmp_path / "questions.txt"
    p.write_text(PLAIN_TEXT, encoding="utf-8")
    return p


@pytest.fixture()
def docx_file(tmp_path: Path) -> Path:
    from docx import Document

    doc = Document()
    for line in PLAIN_TEXT.split("\n"):
        doc.add_paragraph(line)
    p = tmp_path / "questions.docx"
    doc.save(str(p))
    return p
