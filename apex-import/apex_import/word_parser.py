"""Word 文档（.docx）解析。"""

from __future__ import annotations

from pathlib import Path

from .exceptions import ParseError, UnsupportedFormatError
from .models import RawQuestion
from .text_parser import parse_text


def extract_docx_text(file_path: Path | str) -> str:
    """提取 .docx 所有段落文本（按段落换行拼接）。

    Args:
        file_path: .docx 文件路径。

    Returns:
        拼接后的纯文本。

    Raises:
        UnsupportedFormatError: 非 .docx。
        ParseError: 文件损坏或无法打开。
    """
    path = Path(file_path)
    if path.suffix.lower() != ".docx":
        raise UnsupportedFormatError(
            f"仅支持 .docx，得到 {path.suffix}。修复建议：另存为 .docx 后重试。"
        )
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover
        raise ParseError("未安装 python-docx，无法解析 Word。") from exc
    try:
        doc = Document(str(path))
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"无法打开 Word 文档：{exc}。文件可能已损坏。") from exc
    return "\n".join(p.text for p in doc.paragraphs)


def parse_word_doc(file_path: Path | str) -> list[RawQuestion]:
    """解析 Word 文档为题目列表。

    自动识别题号分隔、选项、答案、解析（复用文本解析规则）。

    Args:
        file_path: .docx 路径。

    Returns:
        :class:`RawQuestion` 列表。

    Examples:
        >>> # parse_word_doc("题库.docx")
        >>> True
        True
    """
    text = extract_docx_text(file_path)
    return parse_text(text)
