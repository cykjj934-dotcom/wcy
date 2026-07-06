"""OPML 2.0 格式导出。

输出标准大纲格式，可导入 XMind、MindManager 等思维导图工具。
"""

from __future__ import annotations

from xml.sax.saxutils import quoteattr

from ..models import Mindmap, MindNode


def _outline(node: MindNode, depth: int) -> list[str]:
    indent = "  " * depth
    text = quoteattr(node.display_label)
    extra = ""
    if node.mastery is not None:
        extra += f" _mastery={quoteattr(f'{node.mastery:.2f}')}"
    if node.question_id is not None:
        extra += f" _qid={quoteattr(str(node.question_id))}"
    if not node.children:
        return [f"{indent}<outline text={text}{extra}/>"]
    lines = [f"{indent}<outline text={text}{extra}>"]
    for child in node.children:
        lines.extend(_outline(child, depth + 1))
    lines.append(f"{indent}</outline>")
    return lines


def to_opml(mindmap: Mindmap) -> str:
    """渲染为 OPML 2.0 XML。

    Args:
        mindmap: 思维导图。

    Returns:
        OPML XML 文本。

    Examples:
        >>> from apex_mindmap.models import Mindmap, MindNode, MindmapKind
        >>> mm = Mindmap(MindNode("根", [MindNode("子")]), "标题", MindmapKind.FULL)
        >>> "<opml version=\\"2.0\\">" in to_opml(mm)
        True
    """
    body = "\n".join(_outline(mindmap.root, 3))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<opml version="2.0">\n'
        f"  <head><title>{_escape_text(mindmap.title)}</title></head>\n"
        "  <body>\n"
        f"{body}\n"
        "  </body>\n"
        "</opml>"
    )


def _escape_text(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
