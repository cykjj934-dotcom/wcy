"""自动发现关联：基于 apex-links 推荐并（可选）自动建链。"""

from __future__ import annotations

from apex_db import Database
from apex_links import SuggestedLink, confirm_suggestion, suggest_links


def discover_links(
    db: Database, question_id: int, *, limit: int = 10, min_strength: float = 0.4
) -> list[SuggestedLink]:
    """发现某题可能的关联题（不建链，仅返回建议）。

    Args:
        db: 数据库。
        question_id: 题目 id。
        limit: 最多建议数。
        min_strength: 最低强度。

    Returns:
        :class:`SuggestedLink` 列表。
    """
    return suggest_links(db, question_id, limit=limit, min_strength=min_strength)


def auto_link(
    db: Database, question_id: int, *, min_strength: float = 0.6, limit: int = 5
) -> list[int]:
    """自动为某题建立高强度关联，返回新建链接 id 列表。

    Args:
        db: 数据库。
        question_id: 题目 id。
        min_strength: 自动建链的强度阈值（高于此才自动建）。
        limit: 最多自动建链数。

    Returns:
        新建链接的 id 列表。
    """
    suggestions = discover_links(db, question_id, limit=limit, min_strength=min_strength)
    created: list[int] = []
    for s in suggestions:
        created.append(confirm_suggestion(db, s))
    return created
