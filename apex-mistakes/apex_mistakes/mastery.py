"""错题掌握追踪：连续正确计数与掌握程度。"""

from __future__ import annotations

from apex_db import Database

from .models import MasteryLevel

# 视为「完全掌握」的连续正确次数。
MASTERED_THRESHOLD = 5


def consecutive_correct(db: Database, question_id: int) -> int:
    """统计某题最近一段的连续正确次数（遇到错误即中断）。

    Args:
        db: 数据库。
        question_id: 题目 id。

    Returns:
        连续正确次数（最近一次作答错误则为 0）。

    Examples:
        >>> # consecutive_correct(db, 1)
        >>> True
        True
    """
    rows = db.query_all(
        "SELECT is_correct FROM attempts WHERE question_id = ? ORDER BY created_at DESC, id DESC",
        (question_id,),
    )
    streak = 0
    for r in rows:
        if r["is_correct"]:
            streak += 1
        else:
            break
    return streak


def mastery_level(consecutive: int) -> MasteryLevel:
    """由连续正确次数映射掌握程度。

    Examples:
        >>> mastery_level(0).value
        '未掌握'
        >>> mastery_level(5).value
        '完全掌握'
    """
    if consecutive >= MASTERED_THRESHOLD:
        return MasteryLevel.FULL
    if consecutive >= 3:
        return MasteryLevel.BASIC
    if consecutive >= 1:
        return MasteryLevel.INITIAL
    return MasteryLevel.NOT_MASTERED


def question_mastery(db: Database, question_id: int) -> MasteryLevel:
    """某题当前掌握程度。"""
    return mastery_level(consecutive_correct(db, question_id))


def is_mastered(db: Database, question_id: int, *, threshold: int = MASTERED_THRESHOLD) -> bool:
    """某题是否已完全掌握（连续正确 ≥ threshold 次）。"""
    return consecutive_correct(db, question_id) >= threshold
