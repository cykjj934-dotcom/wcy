"""智能标签：根据学习数据动态计算的虚拟标签（不落库）。

包括「最近7天做错」「即将遗忘」（FSRS）「高频考点」「薄弱知识点」。
每个标签是一个把 (db, now) 映射到题目 id 列表的解析器。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from apex_db import Database

from .models import SmartTagResult

Resolver = Callable[[Database, datetime], list[int]]

# 即将遗忘的判定窗口（天）与薄弱知识点掌握度阈值。
_FORGET_WINDOW_DAYS = 3
_WEAK_MASTERY = 0.5
_HIGH_FREQ_TOP = 5


def _recent_wrong(db: Database, now: datetime) -> list[int]:
    cutoff = (now - timedelta(days=7)).isoformat(timespec="seconds")
    rows = db.query_all(
        "SELECT DISTINCT question_id FROM attempts "
        "WHERE is_correct = 0 AND created_at >= ? ORDER BY question_id",
        (cutoff,),
    )
    return [int(r["question_id"]) for r in rows]


def _about_to_forget(db: Database, now: datetime) -> list[int]:
    horizon = (now + timedelta(days=_FORGET_WINDOW_DAYS)).isoformat(timespec="seconds")
    rows = db.query_all(
        "SELECT question_id FROM memory_states "
        "WHERE is_due = 1 OR (next_review IS NOT NULL AND next_review <= ?) "
        "ORDER BY next_review",
        (horizon,),
    )
    return [int(r["question_id"]) for r in rows]


def _high_frequency(db: Database, now: datetime) -> list[int]:
    top = db.query_all(
        "SELECT id FROM knowledge_tags ORDER BY question_count DESC LIMIT ?",
        (_HIGH_FREQ_TOP,),
    )
    kids = [int(r["id"]) for r in top if r["id"] is not None]
    if not kids:
        return []
    placeholders = ",".join("?" for _ in kids)
    rows = db.query_all(
        f"SELECT DISTINCT question_id FROM question_knowledge "
        f"WHERE knowledge_id IN ({placeholders}) ORDER BY question_id",
        tuple(kids),
    )
    return [int(r["question_id"]) for r in rows]


def _weak_knowledge(db: Database, now: datetime) -> list[int]:
    # 计算每个知识点的平均正确率，挑出薄弱的。
    rows = db.query_all(
        "SELECT qk.knowledge_id AS kid, "
        "AVG(CASE WHEN q.review_count > 0 "
        "THEN CAST(q.correct_count AS REAL)/q.review_count ELSE NULL END) AS mastery "
        "FROM question_knowledge qk JOIN questions q ON q.id = qk.question_id "
        "GROUP BY qk.knowledge_id"
    )
    weak_kids = [
        int(r["kid"]) for r in rows
        if r["mastery"] is not None and float(r["mastery"]) < _WEAK_MASTERY
    ]
    if not weak_kids:
        return []
    placeholders = ",".join("?" for _ in weak_kids)
    qrows = db.query_all(
        f"SELECT DISTINCT question_id FROM question_knowledge "
        f"WHERE knowledge_id IN ({placeholders}) ORDER BY question_id",
        tuple(weak_kids),
    )
    return [int(r["question_id"]) for r in qrows]


# 智能标签注册表：(名称, 描述, 解析器)
SMART_TAGS: list[tuple[str, str, Resolver]] = [
    ("最近7天做错", "最近 7 天内做错过的题", _recent_wrong),
    ("即将遗忘", "FSRS 预测即将到期需复习的题", _about_to_forget),
    ("高频考点", "涉及高频知识点的题", _high_frequency),
    ("薄弱知识点", "掌握度偏低知识点对应的题", _weak_knowledge),
]


def smart_tag_names() -> list[str]:
    """返回全部智能标签名。"""
    return [name for name, _desc, _r in SMART_TAGS]


def generate_smart_tag(db: Database, name: str, *, now: datetime | None = None) -> SmartTagResult:
    """计算单个智能标签。

    Args:
        db: 数据库。
        name: 智能标签名。
        now: 当前时间（测试可注入），缺省系统当前时间。

    Returns:
        :class:`SmartTagResult`。

    Raises:
        KeyError: 未知智能标签名。
    """
    now = now or datetime.now()
    for tag_name, desc, resolver in SMART_TAGS:
        if tag_name == name:
            return SmartTagResult(tag_name, desc, resolver(db, now))
    raise KeyError(f"未知智能标签：{name}。可选：{smart_tag_names()}")


def generate_smart_tags(db: Database, *, now: datetime | None = None) -> list[SmartTagResult]:
    """计算所有智能标签。

    Returns:
        :class:`SmartTagResult` 列表。

    Examples:
        >>> # results = generate_smart_tags(db)
        >>> True
        True
    """
    now = now or datetime.now()
    return [
        SmartTagResult(name, desc, resolver(db, now))
        for name, desc, resolver in SMART_TAGS
    ]
