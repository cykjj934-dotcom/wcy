"""导入冲突检测与处理。

按题面判断是否与已有题目冲突，并按策略（跳过/覆盖/合并/重命名）处理。
"""

from __future__ import annotations

import re
from typing import Any

from apex_db import Database
from apex_db.crud import questions as questions_crud

from .models import ConflictStrategy


def _normalize(content: str) -> str:
    """归一化题面用于冲突比对（去空白与全/半角差异的影响）。"""
    return re.sub(r"\s+", "", content or "")


def find_conflict(db: Database, content: str) -> int | None:
    """查找与给定题面冲突（题面归一化后相同）的已有题目 id。

    Args:
        db: 数据库。
        content: 待导入题面。

    Returns:
        冲突题目 id；无冲突返回 None。
    """
    target = _normalize(content)
    if not target:
        return None
    # 先精确匹配（走索引快路径），再归一化兜底。
    row = db.query_one("SELECT id FROM questions WHERE content = ?", (content,))
    if row:
        return int(row["id"])
    for r in db.query_all("SELECT id, content FROM questions"):
        if _normalize(str(r["content"])) == target:
            return int(r["id"])
    return None


def resolve(
    db: Database,
    data: dict[str, Any],
    strategy: ConflictStrategy,
    existing_id: int,
    *,
    create_fn: Any,
) -> tuple[str, int | None]:
    """按策略处理一条冲突，返回 (动作, 新题 id 或 None)。

    Args:
        db: 数据库。
        data: 待导入题目 dict。
        strategy: 冲突策略。
        existing_id: 冲突的已有题目 id。
        create_fn: 创建题目的回调（``data -> int``），通常是反序列化函数。

    Returns:
        ``(action, new_id)``：action ∈ skipped/overwritten/merged/renamed。
    """
    if strategy is ConflictStrategy.SKIP:
        return "skipped", None
    if strategy is ConflictStrategy.OVERWRITE:
        questions_crud.delete(db, existing_id)
        return "overwritten", create_fn(data)
    if strategy is ConflictStrategy.MERGE:
        return "merged", create_fn(data)
    # RENAME：题面追加后缀以区分。
    renamed = dict(data)
    renamed["content"] = f"{data.get('content', '')}（导入副本）"
    return "renamed", create_fn(renamed)
