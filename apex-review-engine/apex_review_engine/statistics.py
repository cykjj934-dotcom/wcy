"""复盘统计分析：基于真实做题数据，不做空泛建议。"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import _engine as E
from apex_db.crud import questions as questions_crud
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Attempt, Review
from apex_feynman import FeynmanRecorder
from apex_graph import knowledge_mastery as _kn_mastery

from .models import FrequentError, Overview, Period, PeriodType, ReviewResult

_ATTEMPTS = "attempts"
_SNAPSHOT_PREFIX = "review:snapshot:"


def period_attempts(db: Database, period: Period) -> list[Attempt]:
    """本期内的全部作答记录（按时间升序）。"""
    return E.list_rows(
        db, _ATTEMPTS, Attempt,
        where="created_at >= ? AND created_at < ?",
        params=(period.start_iso, period.end_exclusive_iso),
        order_by="created_at ASC",
    )


def _new_questions(db: Database, period: Period) -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS n FROM questions WHERE created_at >= ? AND created_at < ?",
        (period.start_iso, period.end_exclusive_iso),
    )
    return int(row["n"]) if row else 0


def _new_knowledge(db: Database, attempts: list[Attempt]) -> int:
    """本期作答涉及的去重知识点数。"""
    qids = {a.question_id for a in attempts}
    if not qids:
        return 0
    placeholders = ",".join("?" * len(qids))
    rows = db.query_all(
        f"SELECT DISTINCT knowledge_id FROM question_knowledge "
        f"WHERE question_id IN ({placeholders})",
        tuple(qids),
    )
    return len(rows)


def compute_overview(
    db: Database, period: Period, *, recorder: FeynmanRecorder | None = None
) -> Overview:
    """统计本期学习概览。

    Args:
        db: 数据库。
        period: 复盘周期。
        recorder: 可选费曼记录器（统计费曼输出次数）；缺省自动构建。

    Returns:
        :class:`Overview`。
    """
    attempts = period_attempts(db, period)
    correct = sum(1 for a in attempts if a.is_correct)
    recorder = recorder or FeynmanRecorder(db)
    feynman_count = sum(
        1
        for r in recorder.get_records()
        if period.start_iso <= (r.created_at[:10] or "") <= period.end_iso
    )
    return Overview(
        total=len(attempts),
        correct=correct,
        wrong=len(attempts) - correct,
        new_questions=_new_questions(db, period),
        new_knowledge=_new_knowledge(db, attempts),
        feynman_count=feynman_count,
    )


def error_frequency(db: Database, period: Period, *, top: int = 5) -> list[FrequentError]:
    """本期高频错误 TOP N（按错误类型聚合，含典型场景、示例与推荐练习）。

    Args:
        db: 数据库。
        period: 复盘周期。
        top: 返回前 N 类。

    Returns:
        :class:`FrequentError` 列表（不含 root_cause/avoidance，由避坑手册填充）。
    """
    attempts = [a for a in period_attempts(db, period) if not a.is_correct and a.mistake_type]
    by_type: dict[str, list[Attempt]] = {}
    for a in attempts:
        by_type.setdefault(a.mistake_type or "未知", []).append(a)

    ranked = sorted(by_type.items(), key=lambda kv: len(kv[1]), reverse=True)[:top]
    result: list[FrequentError] = []
    for rank, (etype, items) in enumerate(ranked, 1):
        qids = [a.question_id for a in items]
        scenarios = _scenarios(db, qids)
        result.append(
            FrequentError(
                rank=rank,
                error_type=etype,
                count=len(items),
                scenarios=scenarios,
                example_question_id=qids[0] if qids else None,
                recommended_question_ids=_recommend_practice(db, scenarios, exclude=set(qids)),
            )
        )
    return result


def _scenarios(db: Database, question_ids: list[int]) -> list[str]:
    """这些题的去重分类（典型场景）。"""
    seen: list[str] = []
    for qid in question_ids:
        q = questions_crud.get(db, qid)
        if q and q.category and q.category not in seen:
            seen.append(q.category)
    return seen


def _recommend_practice(
    db: Database, categories: list[str], *, exclude: set[int], limit: int = 5
) -> list[int]:
    """从相关分类里挑选练习题（按难度由易到难，排除已错题）。"""
    out: list[int] = []
    for cat in categories or [""]:
        if not cat:
            continue
        for q in questions_crud.list_by_category(db, cat, limit=limit * 2):
            if q.id is not None and q.id not in exclude and q.id not in out:
                out.append(q.id)
            if len(out) >= limit:
                return out
    return out[:limit]


def mastery_snapshot(db: Database) -> dict[int, float]:
    """当前各知识点掌握度快照（knowledge_id → 0-1）。"""
    rows = db.query_all("SELECT id FROM knowledge_tags")
    return {int(r["id"]): _kn_mastery(db, int(r["id"])) for r in rows}


def load_snapshot(db: Database, period_type: PeriodType) -> dict[int, float]:
    """读取上次保存的掌握度快照（用于本期对比）。无则返回空。"""
    raw = reviews_crud.get_config(db, f"{_SNAPSHOT_PREFIX}{period_type.value}")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return {int(k): float(v) for k, v in data.items()} if isinstance(data, dict) else {}


def save_snapshot(db: Database, period_type: PeriodType, snapshot: dict[int, float]) -> None:
    """保存本期掌握度快照（供下次对比）。"""
    reviews_crud.set_config(
        db, f"{_SNAPSHOT_PREFIX}{period_type.value}",
        json.dumps({str(k): v for k, v in snapshot.items()}, ensure_ascii=False),
    )


def persist_review(db: Database, result: ReviewResult, review_type: str) -> int:
    """把复盘结果持久化到 reviews 表，返回 review id。"""
    review = Review(
        review_type=review_type,
        period_start=result.period.start_iso,
        period_end=result.period.end_iso,
        title=result.title,
        content=result.content_markdown,
        summary=f"做题 {result.overview.total} 道，正确率 {result.overview.accuracy:.1%}",
        key_points=json.dumps(result.next_focus, ensure_ascii=False),
        new_questions_count=result.overview.new_questions,
        knowledge_coverage=json.dumps(result.overview.to_dict(), ensure_ascii=False),
        weak_points=json.dumps([w.to_dict() for w in result.weak_points], ensure_ascii=False),
        progress=json.dumps([m.to_dict() for m in result.mastery_changes], ensure_ascii=False),
        methodology=json.dumps(result.methodology, ensure_ascii=False),
    )
    return reviews_crud.create(db, review)
