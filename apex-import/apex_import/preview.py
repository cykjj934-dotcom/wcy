"""导入预览与格式分发。"""

from __future__ import annotations

from pathlib import Path

from .exceptions import ParseError
from .models import ImportPreview, RawQuestion
from .text_parser import parse_markdown, parse_text
from .word_parser import parse_word_doc


def detect_format(file_path: Path | str) -> str:
    """根据扩展名判断格式：``word`` / ``markdown`` / ``text``。"""
    suffix = Path(file_path).suffix.lower()
    if suffix == ".docx":
        return "word"
    if suffix in (".md", ".markdown"):
        return "markdown"
    return "text"


def parse_file(file_path: Path | str) -> list[RawQuestion]:
    """按格式解析文件为题目列表。

    Args:
        file_path: 文件路径（.docx/.md/.txt）。

    Returns:
        :class:`RawQuestion` 列表。

    Raises:
        ParseError: 文件不存在或解析失败。
    """
    path = Path(file_path)
    if not path.exists():
        raise ParseError(f"文件不存在：{path}。")
    fmt = detect_format(path)
    if fmt == "word":
        return parse_word_doc(path)
    text = path.read_text(encoding="utf-8")
    return parse_markdown(text) if fmt == "markdown" else parse_text(text)


def preview_import(file_path: Path | str) -> ImportPreview:
    """导入前预览解析结果（不入库）。

    用户可在 :class:`ImportPreview` 上调整后再正式提交。

    Args:
        file_path: 文件路径。

    Returns:
        :class:`ImportPreview`。

    Examples:
        >>> # preview = preview_import("题库.md"); preview.count
        >>> True
        True
    """
    questions = parse_file(file_path)
    return ImportPreview(file_path=str(file_path), questions=questions)
