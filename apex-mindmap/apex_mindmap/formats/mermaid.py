"""Mermaid mindmap 格式导出。

输出可嵌入 Markdown 的 Mermaid ``mindmap`` 源码，掌握度以 emoji 体现。
"""

from __future__ import annotations

import re

from ..models import Mindmap, MindNode

# Mermaid mindmap 中会破坏语法的 ASCII 括号 → 全角，避免解析错误。
_TRANSLATE = str.maketrans({"(": "（", ")": "）", "[": "【", "]": "】", "{": "｛", "}": "｝"})


def _safe(label: str) -> str:
    label = (label or "").translate(_TRANSLATE)
    return re.sub(r"\s+", " ", label).strip() or "·"


def to_mermaid(mindmap: Mindmap) -> str:
    """渲染为 Mermaid mindmap 源码。

    Args:
        mindmap: 思维导图。

    Returns:
        Mermaid 源码字符串（首行 ``mindmap``）。

    Examples:
        >>> from apex_mindmap.models import Mindmap, MindNode, MindmapKind
        >>> mm = Mindmap(MindNode("根", [MindNode("子")]), "t", MindmapKind.FULL)
        >>> to_mermaid(mm).splitlines()[0]
        'mindmap'
    """
    lines = ["mindmap", f"  root(({_safe(mindmap.root.display_label)}))"]

    def render(node: MindNode, depth: int) -> None:
        for child in node.children:
            indent = "  " * (depth + 1)
            lines.append(f"{indent}{_safe(child.display_label)}")
            render(child, depth + 1)

    render(mindmap.root, 1)
    return "\n".join(lines)
