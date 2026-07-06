"""Markdown 格式 —— 人类可读，适合分享和打印。

导出为结构化 Markdown；导入复用 apex-import 的 Markdown 解析。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apex_import import parse_markdown as _parse_md

from ..exceptions import ImportError_


def export_markdown(questions: list[dict[str, Any]], path: Path | str, *, title: str = "题库导出") -> int:
    """写出 Markdown 文件，返回字节数。"""
    lines = [f"# {title}", "", f"> 共 {len(questions)} 道题", ""]
    for i, q in enumerate(questions, 1):
        lines.append(f"## 题目 {i}")
        meta = []
        if q.get("category"):
            meta.append(f"分类：{q['category']}")
        if q.get("difficulty") is not None:
            meta.append(f"难度：{float(q['difficulty']):.1f}")
        if meta:
            lines.append("- " + " · ".join(meta))
        lines.append("")
        lines.append("### 题目")
        lines.append(str(q.get("content", "")))
        if q.get("answer"):
            lines.append("")
            lines.append("### 答案")
            lines.append(str(q["answer"]))
        for sol in q.get("solutions", []):
            lines.append("")
            lines.append(f"### 解法：{sol.get('method_name', '解法')}")
            lines.append(str(sol.get("content", "")))
        if q.get("knowledge"):
            names = "、".join(k.get("name", "") for k in q["knowledge"])
            lines.append("")
            lines.append(f"**知识点**：{names}")
        lines.append("")
        lines.append("---")
        lines.append("")
    text = "\n".join(lines)
    Path(path).write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def parse_markdown_file(path: Path | str) -> list[dict[str, Any]]:
    """解析 Markdown 文件中的题目（复用 apex-import）。

    Raises:
        ImportError_: 文件无法读取。
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ImportError_(f"无法读取 Markdown 文件：{exc}。") from exc
    raw_questions = _parse_md(text)
    return [_raw_to_dict(rq) for rq in raw_questions]


def _raw_to_dict(rq: Any) -> dict[str, Any]:
    return {
        "content": rq.content, "answer": rq.answer, "category": rq.category,
        "sub_category": rq.sub_category, "difficulty": rq.difficulty,
        "source": "imported",
        "solutions": ([{"method_name": "解析", "content": rq.solution}] if rq.solution else []),
        "knowledge": [{"name": t, "category": rq.category} for t in rq.tags],
    }
