"""Markdown 层级列表格式导出。

输出可编辑、可复制到其他工具的层级列表，掌握度以 emoji 体现。
"""

from __future__ import annotations

from ..models import Mindmap, MindNode


def to_markdown(mindmap: Mindmap) -> str:
    """渲染为 Markdown 层级列表（标题 + 缩进无序列表）。

    Args:
        mindmap: 思维导图。

    Returns:
        Markdown 文本。

    Examples:
        >>> from apex_mindmap.models import Mindmap, MindNode, MindmapKind
        >>> mm = Mindmap(MindNode("根", [MindNode("子")]), "标题", MindmapKind.FULL)
        >>> "# 标题" in to_markdown(mm)
        True
    """
    lines = [f"# {mindmap.title}", "", f"- {mindmap.root.display_label}"]

    def render(node: MindNode, depth: int) -> None:
        for child in node.children:
            lines.append(f"{'  ' * depth}- {child.display_label}")
            render(child, depth + 1)

    render(mindmap.root, 1)
    return "\n".join(lines)
