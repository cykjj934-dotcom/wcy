"""Excel / CSV 表格格式 —— 方便用 Excel 处理与统计分析。

CSV 用标准库实现，始终可用；Excel（.xlsx）需可选依赖 openpyxl，缺失时抛出友好错误。
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from ..exceptions import ImportError_, OptionalDependencyError

# 表格列。
COLUMNS = ["content", "answer", "category", "sub_category", "difficulty", "knowledge"]


def _row(q: dict[str, Any]) -> dict[str, str]:
    knowledge = "、".join(k.get("name", "") for k in q.get("knowledge", []))
    return {
        "content": str(q.get("content", "")),
        "answer": str(q.get("answer", "")),
        "category": str(q.get("category", "")),
        "sub_category": str(q.get("sub_category", "")),
        "difficulty": str(q.get("difficulty", "")),
        "knowledge": knowledge,
    }


def export_csv(questions: list[dict[str, Any]], path: Path | str) -> int:
    """写出 CSV 文件，返回字节数。"""
    p = Path(path)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for q in questions:
            writer.writerow(_row(q))
    return p.stat().st_size


def parse_csv(path: Path | str) -> list[dict[str, Any]]:
    """解析 CSV 文件，返回题目列表。

    Raises:
        ImportError_: 文件无法读取或缺少 content 列。
    """
    p = Path(path)
    try:
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError as exc:
        raise ImportError_(f"无法读取 CSV 文件：{exc}。") from exc
    out: list[dict[str, Any]] = []
    for row in rows:
        content = (row.get("content") or "").strip()
        if not content:
            continue
        out.append(_row_to_question(row))
    return out


def _row_to_question(row: dict[str, str]) -> dict[str, Any]:
    knowledge_names = [s for s in (row.get("knowledge") or "").split("、") if s.strip()]
    try:
        difficulty = float(row.get("difficulty") or 0.5)
    except ValueError:
        difficulty = 0.5
    return {
        "content": row["content"].strip(), "answer": (row.get("answer") or "").strip(),
        "category": (row.get("category") or "").strip(),
        "sub_category": (row.get("sub_category") or "").strip(),
        "difficulty": difficulty, "source": "imported",
        "knowledge": [{"name": n.strip(), "category": (row.get("category") or "").strip()}
                      for n in knowledge_names],
    }


def export_excel(questions: list[dict[str, Any]], path: Path | str) -> int:
    """写出 Excel (.xlsx) 文件，返回字节数。

    Raises:
        OptionalDependencyError: 未安装 openpyxl。
    """
    try:
        from openpyxl import Workbook  # type: ignore
    except ImportError as exc:
        raise OptionalDependencyError(
            "导出 Excel 需要 openpyxl。修复建议：uv add openpyxl 或改用 CSV 导出。"
        ) from exc

    wb = Workbook()  # pragma: no cover - 需安装 openpyxl
    ws = wb.active  # pragma: no cover
    ws.title = "题库"  # pragma: no cover
    ws.append(COLUMNS)  # pragma: no cover
    for q in questions:  # pragma: no cover
        row = _row(q)  # pragma: no cover
        ws.append([row[c] for c in COLUMNS])  # pragma: no cover
    p = Path(path)  # pragma: no cover
    wb.save(p)  # pragma: no cover
    return p.stat().st_size  # pragma: no cover
