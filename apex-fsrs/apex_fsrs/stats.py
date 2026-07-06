"""多维度记忆追踪与分析：题目/知识点/解法/分类维度 + 记忆健康度。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from apex_db import Database

from .algorithm import retrievability


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def question_current_r(db: Database, question_id: int, *, now: datetime | None = None) -> float:
    """某题当前可提取性 R（无记忆状态返回 0）。"""
    row = db.query_one(
        "SELECT stability, last_review FROM memory_states WHERE question_id = ?",
        (question_id,),
    )
    if row is None or not row["stability"]:
        return 0.0
    now = now or datetime.now()
    last = _parse(row["last_review"])
    elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
    return round(retrievability(elapsed, float(row["stability"])), 4)


@dataclass(slots=True)
class MasteryEntry:
    """某维度（知识点/分类/方法）的掌握度。"""

    name: str
    mastery: float  # 0-100
    item_count: int


def knowledge_mastery(db: Database, *, now: datetime | None = None) -> list[MasteryEntry]:
    """各知识点掌握度（其关联题目当前 R 的均值 ×100），按掌握度升序（薄弱在前）。"""
    now = now or datetime.now()
    rows = db.query_all("SELECT id, name FROM knowledge_tags")
    entries: list[MasteryEntry] = []
    for r in rows:
        qids = [
            int(x["question_id"]) for x in db.query_all(
                "SELECT question_id FROM question_knowledge WHERE knowledge_id = ?", (r["id"],)
            )
        ]
        if not qids:
            continue
        scores = [question_current_r(db, qid, now=now) for qid in qids]
        mastery = round(sum(scores) / len(scores) * 100, 2)
        entries.append(MasteryEntry(name=r["name"], mastery=mastery, item_count=len(qids)))
    entries.sort(key=lambda e: e.mastery)
    return entries


def weak_knowledge_top(db: Database, n: int = 10, *, now: datetime | None = None) -> list[MasteryEntry]:
    """薄弱知识点 TOP N（掌握度最低）。"""
    return knowledge_mastery(db, now=now)[:n]


def category_mastery(db: Database, *, now: datetime | None = None) -> list[MasteryEntry]:
    """各一级分类掌握度，按掌握度升序。"""
    now = now or datetime.now()
    rows = db.query_all("SELECT DISTINCT category FROM questions WHERE category != ''")
    entries: list[MasteryEntry] = []
    for r in rows:
        qids = [
            int(x["id"]) for x in db.query_all(
                "SELECT id FROM questions WHERE category = ?", (r["category"],)
            )
        ]
        scores = [question_current_r(db, qid, now=now) for qid in qids]
        mastery = round(sum(scores) / len(scores) * 100, 2) if scores else 0.0
        entries.append(MasteryEntry(name=r["category"], mastery=mastery, item_count=len(qids)))
    entries.sort(key=lambda e: e.mastery)
    return entries


def method_mastery(db: Database) -> list[MasteryEntry]:
    """各解题方法掌握度：使用该方法作答的正确率 ×100。"""
    rows = db.query_all(
        "SELECT s.method_category AS method, "
        "COUNT(*) AS total, SUM(a.is_correct) AS correct "
        "FROM attempts a JOIN solutions s ON s.id = a.used_solution_id "
        "WHERE s.method_category != '' GROUP BY s.method_category"
    )
    entries: list[MasteryEntry] = []
    for r in rows:
        total = int(r["total"])
        correct = int(r["correct"] or 0)
        mastery = round(correct / total * 100, 2) if total else 0.0
        entries.append(MasteryEntry(name=r["method"], mastery=mastery, item_count=total))
    entries.sort(key=lambda e: e.mastery)
    return entries


def memory_health(db: Database, *, now: datetime | None = None) -> dict[str, float]:
    """整体记忆健康度评分（0-100）与构成。"""
    now = now or datetime.now()
    rows = db.query_all("SELECT question_id, stability, last_review, next_review FROM memory_states")
    if not rows:
        return {"health": 0.0, "tracked": 0, "avg_retrievability": 0.0, "overdue": 0}
    rs: list[float] = []
    overdue = 0
    for r in rows:
        last = _parse(r["last_review"])
        elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
        rs.append(retrievability(elapsed, float(r["stability"])) if r["stability"] else 0.0)
        nxt = _parse(r["next_review"])
        if nxt and nxt < now:
            overdue += 1
    avg_r = sum(rs) / len(rs)
    overdue_ratio = overdue / len(rows)
    health = round(max(0.0, avg_r * 100 - overdue_ratio * 20), 2)
    return {
        "health": health,
        "tracked": len(rows),
        "avg_retrievability": round(avg_r, 4),
        "overdue": overdue,
    }


def forgetting_curve(
    stability: float, *, max_days: int = 30, points: int = 31
) -> list[tuple[float, float]]:
    """生成遗忘曲线数据 ``[(天, R), ...]``，用于可视化。"""
    if points < 2:
        points = 2
    step = max_days / (points - 1)
    return [
        (round(i * step, 2), round(retrievability(i * step, stability), 4))
        for i in range(points)
    ]


def due_forecast(db: Database, *, days: int = 7, now: datetime | None = None) -> list[tuple[str, int]]:
    """未来 N 天每日到期复习量预测 ``[(日期, 数量), ...]``。"""
    now = now or datetime.now()
    forecast: list[tuple[str, int]] = []
    rows = db.query_all("SELECT next_review FROM memory_states WHERE next_review IS NOT NULL")
    dues = [_parse(r["next_review"]) for r in rows]
    for d in range(days):
        day = (now + timedelta(days=d)).date()
        count = sum(1 for nr in dues if nr and nr.date() == day)
        forecast.append((day.isoformat(), count))
    return forecast
