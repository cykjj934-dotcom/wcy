"""JSON 格式 —— 结构化、可读、可编辑，方便程序处理。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..exceptions import ImportError_

FORMAT_NAME = "apex-json"
FORMAT_VERSION = 1


def export_json(
    questions: list[dict[str, Any]], path: Path | str, *, exported_at: str
) -> int:
    """写出 JSON 文件，返回字节数。"""
    bundle = {
        "format": FORMAT_NAME, "version": FORMAT_VERSION, "exported_at": exported_at,
        "count": len(questions), "questions": questions,
    }
    text = json.dumps(bundle, ensure_ascii=False, indent=2)
    Path(path).write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def parse_json(path: Path | str) -> list[dict[str, Any]]:
    """解析 JSON 文件，返回题目列表。

    兼容两种结构：``{"questions": [...]}`` 信封或直接的题目数组。

    Raises:
        ImportError_: 文件非法。
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportError_(
            f"无法解析 JSON 文件：{exc}。修复建议：确认是合法 JSON 且含 questions 数组。"
        ) from exc
    if isinstance(data, dict):
        questions = data.get("questions", [])
    elif isinstance(data, list):
        questions = data
    else:
        raise ImportError_("JSON 结构不符合预期（应为对象或数组）。")
    return [q for q in questions if isinstance(q, dict) and str(q.get("content", "")).strip()]
