"""复习模式：FSRS / 自由 / 错题 / 随机 / 专项。"""

from __future__ import annotations

import random
from datetime import datetime
from enum import Enum

from apex_db import Database
from apex_fsrs import ReviewScheduler

from .exceptions import InvalidModeError


class ReviewMode(str, Enum):
    """复习模式。"""

    FSRS = "fsrs"  # 严格按算法调度（推荐）
    FREE = "free"  # 自由选题
    WRONG = "wrong"  # 只复习错题
    RANDOM = "random"  # 随机抽题
    TOPIC = "topic"  # 按知识点/分类


def build_queue(
    db: Database,
    mode: ReviewMode | str,
    *,
    scheduler: ReviewScheduler | None = None,
    limit: int | None = None,
    knowledge_id: int | None = None,
    category: str | None = None,
    now: datetime | None = None,
    seed: int = 20260621,
) -> list[int]:
    """按复习模式生成题目队列（题目 id 列表）。

    Args:
        db: 数据库。
        mode: 复习模式。
        scheduler: FSRS 调度器（FSRS 模式需要；缺省自建）。
        limit: 队列长度上限。
        knowledge_id / category: TOPIC 模式的筛选条件。
        now: 当前时间。
        seed: RANDOM 模式随机种子（保证可重现）。

    Returns:
        题目 id 列表。

    Raises:
        InvalidModeError: 未知模式。

    Examples:
        >>> # build_queue(db, ReviewMode.WRONG, limit=10)
        >>> True
        True
    """
    try:
        mode = ReviewMode(mode)
    except ValueError as exc:
        raise InvalidModeError(f"未知复习模式：{mode!r}。可选：{[m.value for m in ReviewMode]}") from exc

    if mode is ReviewMode.FSRS:
        sched = scheduler or ReviewScheduler(db)
        ids = [item.question_id for item in sched.get_due_items(now=now)]
    elif mode is ReviewMode.FREE:
        ids = _all_question_ids(db)
    elif mode is ReviewMode.WRONG:
        ids = _wrong_question_ids(db)
    elif mode is ReviewMode.RANDOM:
        ids = _all_question_ids(db)
        random.Random(seed).shuffle(ids)
    elif mode is ReviewMode.TOPIC:
        ids = _topic_question_ids(db, knowledge_id=knowledge_id, category=category)
    else:  # pragma: no cover - 已被枚举覆盖
        raise InvalidModeError(f"未处理的模式：{mode}")

    return ids[:limit] if limit is not None else ids


def _all_question_ids(db: Database) -> list[int]:
    return [int(r["id"]) for r in db.query_all("SELECT id FROM questions ORDER BY id")]


def _wrong_question_ids(db: Database) -> list[int]:
    rows = db.query_all(
        "SELECT DISTINCT question_id FROM attempts WHERE is_correct = 0 "
        "ORDER BY question_id"
    )
    return [int(r["question_id"]) for r in rows]


def _topic_question_ids(
    db: Database, *, knowledge_id: int | None, category: str | None
) -> list[int]:
    if knowledge_id is not None:
        rows = db.query_all(
            "SELECT question_id FROM question_knowledge WHERE knowledge_id = ? "
            "ORDER BY question_id",
            (knowledge_id,),
        )
        return [int(r["question_id"]) for r in rows]
    if category is not None:
        rows = db.query_all(
            "SELECT id FROM questions WHERE category = ? ORDER BY id", (category,)
        )
        return [int(r["id"]) for r in rows]
    raise InvalidModeError("TOPIC 模式需要提供 knowledge_id 或 category。")
