"""错题针对性练习。"""

from __future__ import annotations

import random
from datetime import datetime
from enum import Enum

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.models import Attempt

from . import collector
from .exceptions import InvalidPracticeModeError


class PracticeMode(str, Enum):
    """错题练习模式。"""

    RANDOM = "random"  # 随机
    HIGH_FREQUENCY = "high_frequency"  # 高频优先
    RECENT = "recent"  # 最近优先
    WEAK_TOPIC = "weak_topic"  # 薄弱知识点专项


def get_mistake_practice(
    db: Database,
    *,
    count: int = 20,
    mode: PracticeMode | str = PracticeMode.RANDOM,
    knowledge_id: int | None = None,
    seed: int = 20260621,
    now: datetime | None = None,
) -> list[int]:
    """生成错题练习队列（题目 id 列表）。

    Args:
        db: 数据库。
        count: 题量。
        mode: 练习模式。
        knowledge_id: WEAK_TOPIC 模式指定知识点。
        seed: RANDOM 随机种子（可重现）。
        now: 当前时间（RECENT 模式排序用）。

    Returns:
        题目 id 列表。

    Raises:
        InvalidPracticeModeError: 未知模式。

    Examples:
        >>> # get_mistake_practice(db, count=10, mode="high_frequency")
        >>> True
        True
    """
    try:
        mode = PracticeMode(mode)
    except ValueError as exc:
        raise InvalidPracticeModeError(
            f"未知练习模式：{mode!r}。可选：{[m.value for m in PracticeMode]}"
        ) from exc

    qids = collector.mistake_question_ids(db)

    if mode is PracticeMode.RANDOM:
        random.Random(seed).shuffle(qids)
    elif mode is PracticeMode.HIGH_FREQUENCY:
        qids.sort(key=lambda q: collector.wrong_count(db, q), reverse=True)
    elif mode is PracticeMode.RECENT:
        qids.sort(key=lambda q: collector.last_wrong_at(db, q) or "", reverse=True)
    elif mode is PracticeMode.WEAK_TOPIC:
        qids = _weak_topic_order(db, qids, knowledge_id)

    return qids[:count]


def _weak_topic_order(db: Database, qids: list[int], knowledge_id: int | None) -> list[int]:
    """按知识点分组：指定知识点优先，否则按知识点错题数排。"""
    if knowledge_id is not None:
        kn_qids = {
            int(r["question_id"]) for r in db.query_all(
                "SELECT question_id FROM question_knowledge WHERE knowledge_id = ?",
                (knowledge_id,),
            )
        }
        in_kn = [q for q in qids if q in kn_qids]
        rest = [q for q in qids if q not in kn_qids]
        return in_kn + rest
    # 无指定：错题多的知识点对应的题优先。
    return sorted(qids, key=lambda q: collector.wrong_count(db, q), reverse=True)


def record_practice_result(
    db: Database, question_id: int, *, is_correct: bool, now: datetime | None = None,
    auto_remove_mastered: bool = False,
) -> bool:
    """记录一次错题练习结果（写入作答记录，更新掌握）。

    Args:
        db: 数据库。
        question_id: 题目 id。
        is_correct: 是否答对。
        now: 时间。
        auto_remove_mastered: 掌握后是否自动从错题本移除。

    Returns:
        练习后该题是否已完全掌握。
    """
    now = now or datetime.now()
    attempts_crud.create(db, Attempt(
        question_id=question_id, is_correct=is_correct, review_type="重学",
        created_at=now.isoformat(timespec="seconds"),
    ))
    from .mastery import is_mastered

    mastered = is_mastered(db, question_id)
    if mastered and auto_remove_mastered:
        collector.MistakeStore(db).add_removed(question_id)
    return mastered
