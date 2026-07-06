"""Anki 格式 —— 导出为 Anki 可直接导入的制表符分隔文本（front/back/tags）。

注：Anki 原生 .apkg 的 collection schema 版本敏感、依赖较重；此处导出 Anki「文本导入」
所用的 TSV（首行注释声明列与分隔符），可在 Anki 的「文件→导入」中直接导入为卡片，
并保留知识点作为标签。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Anki 文本导入支持的头部声明。
_HEADER = ["#separator:tab", "#html:false", "#columns:Front\tBack\tTags"]


def _escape(text: str) -> str:
    # Anki TSV：制表符与换行需转义，避免破坏列结构。
    return (text or "").replace("\t", " ").replace("\r", " ").replace("\n", "<br>")


def export_anki(questions: list[dict[str, Any]], path: Path | str) -> int:
    """写出 Anki 可导入的 TSV 文件，返回字节数。

    Args:
        questions: 已序列化的题目列表。
        path: 输出路径（建议 .txt）。

    Returns:
        文件字节数。
    """
    lines = list(_HEADER)
    for q in questions:
        front = _escape(str(q.get("content", "")))
        back = _escape(str(q.get("answer", "")))
        tags = " ".join(
            _escape(k.get("name", "")).replace(" ", "_")
            for k in q.get("knowledge", []) if k.get("name")
        )
        if not front:
            continue
        lines.append(f"{front}\t{back}\t{tags}")
    text = "\n".join(lines) + "\n"
    Path(path).write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))
