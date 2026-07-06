"""Quizlet 格式 —— 导出为 Quizlet 可导入的闪卡（term/definition）。

Quizlet 的「从文本导入」支持自定义「词条/释义」与「卡片」分隔符。此处用制表符分隔
词条与释义、换行分隔卡片（Quizlet 默认即支持），term=题面、definition=答案。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

TERM_SEP = "\t"
CARD_SEP = "\n"


def _clean(text: str) -> str:
    return (text or "").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()


def export_quizlet(questions: list[dict[str, Any]], path: Path | str) -> int:
    """写出 Quizlet 可导入的文本，返回字节数。

    Args:
        questions: 已序列化的题目列表。
        path: 输出路径。

    Returns:
        文件字节数。
    """
    cards: list[str] = []
    for q in questions:
        term = _clean(str(q.get("content", "")))
        definition = _clean(str(q.get("answer", ""))) or "（见解析）"
        if term:
            cards.append(f"{term}{TERM_SEP}{definition}")
    text = CARD_SEP.join(cards) + ("\n" if cards else "")
    Path(path).write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))
