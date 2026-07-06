"""思维导图生成器（统一入口）。

提供全库/分类/月度/错题四类思维导图的生成，以及 Mermaid/Markdown/OPML 多格式导出与
保存。掌握度颜色编码、点击跳转所需的题目 id 都已包含在节点中。
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from apex_db import Database
from apex_logger import get_logger

from .category_map import generate_category_mindmap
from .exceptions import EmptyMindmapError, UnknownFormatError
from .formats import to_markdown, to_mermaid, to_opml
from .full_map import generate_full_mindmap
from .mistake_map import generate_mistake_mindmap
from .models import Mindmap
from .monthly_map import generate_monthly_mindmap

_logger = get_logger("apex.mindmap")

# 导出格式 → 渲染函数。
EXPORTERS: dict[str, Callable[[Mindmap], str]] = {
    "mermaid": to_mermaid,
    "mmd": to_mermaid,
    "markdown": to_markdown,
    "md": to_markdown,
    "opml": to_opml,
}

# 文件后缀 → 格式。
_SUFFIX_FORMAT = {".mmd": "mermaid", ".mermaid": "mermaid", ".md": "markdown",
                  ".markdown": "markdown", ".opml": "opml"}


def export_mindmap(mindmap: Mindmap, fmt: str = "mermaid") -> str:
    """把思维导图导出为指定格式的文本。

    Args:
        mindmap: 思维导图。
        fmt: ``mermaid`` / ``markdown`` / ``opml``（含别名 mmd/md）。

    Returns:
        渲染后的文本。

    Raises:
        UnknownFormatError: 不支持的格式。
        EmptyMindmapError: 思维导图无任何内容（仅根节点）。
    """
    exporter = EXPORTERS.get(fmt.lower())
    if exporter is None:
        raise UnknownFormatError(
            f"不支持的导出格式：{fmt!r}。修复建议：使用 mermaid/markdown/opml 之一。"
        )
    if mindmap.is_empty:
        raise EmptyMindmapError(
            "思维导图没有内容（仅根节点），无法导出。修复建议：检查题库/筛选条件是否为空。"
        )
    return exporter(mindmap)


def save_mindmap(mindmap: Mindmap, path: Path | str, *, fmt: str | None = None) -> Path:
    """渲染并保存思维导图到文件（格式可由后缀推断）。

    Args:
        mindmap: 思维导图。
        path: 输出路径。
        fmt: 显式格式；缺省按文件后缀推断，无法推断则用 markdown。

    Returns:
        写入的文件路径。
    """
    p = Path(path)
    resolved = fmt or _SUFFIX_FORMAT.get(p.suffix.lower(), "markdown")
    p.write_text(export_mindmap(mindmap, resolved), encoding="utf-8")
    _logger.info("思维导图已保存：%s（%s）", p, resolved)
    return p


class MindmapGenerator:
    """思维导图生成器门面。"""

    def __init__(self, db: Database) -> None:
        """
        Args:
            db: 数据库。
        """
        self.db = db

    def full(self) -> Mindmap:
        """全库知识体系思维导图。"""
        return generate_full_mindmap(self.db)

    def category(self, category: str) -> Mindmap:
        """某一级分类的思维导图。"""
        return generate_category_mindmap(self.db, category)

    def monthly(self, year: int, month: int) -> Mindmap:
        """某月学习思维导图。"""
        return generate_monthly_mindmap(self.db, year, month)

    def mistakes(self) -> Mindmap:
        """错题分布思维导图。"""
        return generate_mistake_mindmap(self.db)

    def export(self, mindmap: Mindmap, fmt: str = "mermaid") -> str:
        """导出为指定格式文本。"""
        return export_mindmap(mindmap, fmt)

    def save(self, mindmap: Mindmap, path: Path | str, *, fmt: str | None = None) -> Path:
        """保存到文件。"""
        return save_mindmap(mindmap, path, fmt=fmt)
