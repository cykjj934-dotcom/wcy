"""apex-import — Project Apex 文档导入解析。

从 Word / 文本 / Markdown 导入题目，自动解析、拆分、结构化、批量入库，
支持导入预览、错误报告、历史与回滚。

典型用法::

    from apex_import import preview_import, commit_preview, import_batch
    preview = preview_import("题库.md")          # 预览（可编辑）
    result = commit_preview(db, preview)         # 确认导入
    print(result.error_report())
"""

from __future__ import annotations

from .batch import commit_preview, import_batch, import_raw_questions
from .exceptions import (
    ImportError_,
    ImportRecordNotFoundError,
    ParseError,
    UnsupportedFormatError,
)
from .history import ImportHistory
from .models import (
    FailReason,
    ImportFailure,
    ImportPreview,
    ImportRecord,
    ImportResult,
    RawQuestion,
    looks_like_placeholder,
)
from .preview import detect_format, parse_file, preview_import
from .text_parser import parse_exam_document, parse_markdown, parse_text
from .word_parser import extract_docx_text, parse_word_doc

__all__ = [
    "FailReason",
    "ImportError_",
    "ImportFailure",
    "ImportHistory",
    "ImportPreview",
    "ImportRecord",
    "ImportRecordNotFoundError",
    "ImportResult",
    "ParseError",
    "RawQuestion",
    "UnsupportedFormatError",
    "commit_preview",
    "detect_format",
    "extract_docx_text",
    "import_batch",
    "import_raw_questions",
    "looks_like_placeholder",
    "parse_exam_document",
    "parse_file",
    "parse_markdown",
    "parse_text",
    "parse_word_doc",
    "preview_import",
]

__version__ = "0.1.0"
