"""apex-import — Project Apex 文档文本解析。

把粘贴文本 / txt / md 中的题目切分为结构化条目（题干/选项/答案），
供 apex-web 的文档导入（core/doc_import.py）做预览与入库。

v5.7 起本包只保留解析层：批量入库/历史回滚/Word 解析已移除——
入库走 apex-web 自己的 doc_import 管线（查重 + AI 增强 + 自动配图），
docx/pdf 的文本抽取也由 doc_import 完成。

典型用法::

    from apex_import import parse_text
    questions = parse_text(raw_text)
"""

from __future__ import annotations

from .exceptions import (
    ImportError_,
    ImportRecordNotFoundError,
    ParseError,
    UnsupportedFormatError,
)
from .models import (
    FailReason,
    ImportFailure,
    ImportPreview,
    ImportRecord,
    ImportResult,
    RawQuestion,
    looks_like_placeholder,
)
from .text_parser import parse_exam_document, parse_markdown, parse_text

__all__ = [
    "FailReason",
    "ImportError_",
    "ImportFailure",
    "ImportPreview",
    "ImportRecord",
    "ImportRecordNotFoundError",
    "ImportResult",
    "ParseError",
    "RawQuestion",
    "UnsupportedFormatError",
    "looks_like_placeholder",
    "parse_exam_document",
    "parse_markdown",
    "parse_text",
]

__version__ = "0.2.0"
