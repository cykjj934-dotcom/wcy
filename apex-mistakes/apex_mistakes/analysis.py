"""错题分析：统计、薄弱点、高频错题。"""

from __future__ import annotations

from datetime import datetime, timedelta

from apex_db import Database

from . import collector
from .mastery import is_mastered
from .models import MistakeStats, MistakeType, WeakPoint


def mistake_stats(db: Database, *, now: datetime | None = None) -> MistakeStats:
    """错题整体统计。

    Args:
        db: 数据库。
        now: 当前时间（用于本周/本月）。

    Returns:
        :class:`MistakeStats`。
    """
    now = now or datetime.now()
    qids = collector.mistake_question_ids(db)

    by_category: dict[str, int] = {}
    by_error_type: dict[str, int] = {}
    mastered = 0
    for qid in qids:
        q = db.query_one("SELECT category FROM questions WHERE id = ?", (qid,))
        cat = (q["category"] if q else "") or "未分类"
        by_category[cat] = by_category.get(cat, 0) + 1
        for t in collector.error_types(db, qid):
            by_error_type[t.value] = by_error_type.get(t.value, 0) + 1
        if is_mastered(db, qid):
            mastered += 1

    high_freq = sorted(
        qids, key=lambda q: collector.wrong_count(db, q), reverse=True
    )[:10]
    high_freq = [q for q in high_freq if collector.is_high_frequency(db, q)]

    return MistakeStats(
        total=len(qids),
        by_category=by_category,
        by_error_type=by_error_type,
        high_frequency=high_freq,
        week_added=_added_since(db, now - timedelta(days=7)),
        month_added=_added_since(db, now - timedelta(days=30)),
        mastered_count=mastered,
    )


def get_weak_points(db: Database, *, top: int = 10) -> list[WeakPoint]:
    """薄弱知识点分析：按知识点统计错题数与正确率，给出强化建议。

    Args:
        db: 数据库。
        top: 返回前 N 个最薄弱的。

    Returns:
        :class:`WeakPoint` 列表（最薄弱在前）。
    """
    mistake_qids = set(collector.mistake_question_ids(db))
    rows = db.query_all("SELECT id, name FROM knowledge_tags")
    weak: list[WeakPoint] = []
    for r in rows:
        kid = int(r["id"])
        q_rows = db.query_all(
            "SELECT question_id FROM question_knowledge WHERE knowledge_id = ?", (kid,)
        )
        kn_qids = [int(x["question_id"]) for x in q_rows]
        if not kn_qids:
            continue
        mistake_in_kn = sum(1 for q in kn_qids if q in mistake_qids)
        if mistake_in_kn == 0:
            continue
        accuracy = _knowledge_accuracy(db, kn_qids)
        weak.append(WeakPoint(
            knowledge_id=kid, name=r["name"], mistake_count=mistake_in_kn,
            accuracy=accuracy, suggestion=_suggestion(mistake_in_kn, accuracy),
        ))
    # 错题多、正确率低的排前面。
    weak.sort(key=lambda w: (-w.mistake_count, w.accuracy))
    return weak[:top]


def high_frequency_mistakes(db: Database, *, top: int = 10) -> list[int]:
    """高频错题 TOP N（错误次数最多）。"""
    qids = collector.mistake_question_ids(db)
    ranked = sorted(qids, key=lambda q: collector.wrong_count(db, q), reverse=True)
    return [q for q in ranked if collector.is_high_frequency(db, q)][:top]


def _knowledge_accuracy(db: Database, qids: list[int]) -> float:
    if not qids:
        return 0.0
    placeholders = ",".join("?" for _ in qids)
    row = db.query_one(
        f"SELECT COUNT(*) AS total, SUM(is_correct) AS correct FROM attempts "
        f"WHERE question_id IN ({placeholders})",
        tuple(qids),
    )
    total = int(row["total"]) if row else 0
    correct = int(row["correct"] or 0) if row else 0
    return round(correct / total, 4) if total else 0.0


def _suggestion(mistake_count: int, accuracy: float) -> str:
    if accuracy < 0.4:
        return "该知识点掌握很弱，建议从基础概念重新学习并多加练习。"
    if accuracy < 0.7:
        return "该知识点有待加强，建议针对性练习相关错题。"
    return "该知识点基本掌握，注意巩固易错点。"


def _added_since(db: Database, since: datetime) -> int:
    """统计 since 之后首次做错的题数（近似新增错题）。"""
    iso = since.isoformat(timespec="seconds")
    rows = db.query_all(
        "SELECT question_id, MIN(created_at) AS first_wrong FROM attempts "
        "WHERE is_correct = 0 GROUP BY question_id"
    )
    removed = collector.MistakeStore(db).removed_ids()
    return sum(
        1 for r in rows
        if r["first_wrong"] and r["first_wrong"] >= iso and int(r["question_id"]) not in removed
    )
