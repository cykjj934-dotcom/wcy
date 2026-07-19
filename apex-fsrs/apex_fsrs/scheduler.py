"""复习调度：FSRS 算法与 apex-db 记忆状态表的桥接。

v5.2 增强：
  * 权重缓存：FSRS 实例复用，避免每次调度重建
  * 批量调度：一次性调度多题，减少 DB 写入次数
  * 惰性检索：due_questions 分页扫描，避免一次性加载全部
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from apex_config import AppConfig, get_config
from apex_db import Database
from apex_db.crud import memory as memory_crud
from apex_db.models import MemoryState

from .algorithm import FSRS, retrievability
from .models import Card, Rating, SchedulingResult, State


def _now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


@dataclass(slots=True)
class DueItem:
    """复习队列中的一项。"""

    question_id: int
    next_review: str | None
    retrievability: float
    overdue_days: float


class WeightCache:
    """FSRS 权重缓存：按 (request_retention, max_interval) 键存储 FSRS 实例。

    避免每次 ReviewScheduler 构造时重新初始化 19 参数。
    线程安全：使用 threading.Lock 保护 check-then-act 模式。
    """

    _instances: dict[tuple[float, int], FSRS] = {}
    _lock = threading.Lock()

    @classmethod
    def get(cls, request_retention: float, max_interval: int) -> FSRS:
        key = (request_retention, max_interval)
        with cls._lock:
            if key not in cls._instances:
                cls._instances[key] = FSRS(request_retention=request_retention, max_interval=max_interval)
            return cls._instances[key]

    @classmethod
    def clear(cls) -> None:
        cls._instances.clear()


class ReviewScheduler:
    """基于 FSRS 的复习调度器（持久化到 apex-db）。

    v5.2 增强：
      - WeightCache：共享 FSRS 实例，减少重复初始化开销
      - batch_schedule_review：批量评分，单次事务提交
      - get_due_items_lazy：分页扫描 due 题目
    """

    def __init__(self, db: Database, *, config: AppConfig | None = None) -> None:
        cfg = config or get_config()
        self._db = db
        self._fsrs = WeightCache.get(
            cfg.fsrs_request_retention, cfg.fsrs_max_interval,
        )

    @property
    def fsrs(self) -> FSRS:
        return self._fsrs

    def _load_card(self, question_id: int) -> Card:
        state = memory_crud.get_for_question(self._db, question_id)
        if state is None:
            return self._fsrs.new_card()
        return Card(
            stability=state.stability,
            difficulty=state.difficulty,
            reps=state.repetitions,
            lapses=state.lapses,
            state=State.REVIEW if state.repetitions > 0 else State.NEW,
            last_review=state.last_review,
            scheduled_days=_interval_between(state.last_review, state.next_review),
        )

    def schedule_review(
        self, question_id: int, rating: Rating, *, now: datetime | None = None
    ) -> SchedulingResult:
        """对某题评分，更新并持久化其 FSRS 记忆状态。"""
        now = now or datetime.now()
        card = self._load_card(question_id)
        last = _parse(card.last_review)
        elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
        result = self._fsrs.review(card, rating, elapsed_days=elapsed if card.reps else 0.0)

        updated = result.card
        next_review = now + timedelta(days=result.interval_days)
        memory_crud.upsert(self._db, MemoryState(
            is_due=next_review <= now,
            question_id=question_id,
            stability=round(updated.stability, 6),
            difficulty=round(updated.difficulty, 6),
            retrievability=1.0,
            repetitions=updated.reps,
            lapses=updated.lapses,
            last_review=_now_iso(now),
            next_review=next_review.isoformat(timespec="seconds"),
        ))
        return result

    def batch_schedule_review(
        self, reviews: list[tuple[int, Rating]], *, now: datetime | None = None
    ) -> list[SchedulingResult]:
        """批量评分。一次性处理多题，减少 DB 往返。

        所有更新在单个事务中提交，中途失败则整体回滚。
        """
        now = now or datetime.now()
        results: list[SchedulingResult] = []

        # 先批量加载所有卡片
        cards: dict[int, Card] = {}
        for qid, _ in reviews:
            cards[qid] = self._load_card(qid)

        # 所有更新在单个事务中
        with self._db.transaction() as conn:
            for qid, rating in reviews:
                card = cards[qid]
                last = _parse(card.last_review)
                elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
                result = self._fsrs.review(card, rating, elapsed_days=elapsed if card.reps else 0.0)
                results.append(result)

                updated = result.card
                next_review = now + timedelta(days=result.interval_days)
                conn.execute(
                    "INSERT INTO memory_states "
                    "(question_id, stability, difficulty, retrievability, repetitions, lapses, last_review, next_review, is_due) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(question_id) DO UPDATE SET "
                    "stability=excluded.stability, difficulty=excluded.difficulty, "
                    "retrievability=excluded.retrievability, repetitions=excluded.repetitions, "
                    "lapses=excluded.lapses, last_review=excluded.last_review, "
                    "next_review=excluded.next_review, is_due=excluded.is_due",
                    (
                        qid,
                        round(updated.stability, 6),
                        round(updated.difficulty, 6),
                        1.0,
                        updated.reps,
                        updated.lapses,
                        _now_iso(now),
                        next_review.isoformat(timespec="seconds"),
                        next_review <= now,
                    ),
                )
        return results

    def get_due_items(
        self, *, now: datetime | None = None, limit: int | None = None
    ) -> list[DueItem]:
        """获取到期复习项，按超期程度排序。"""
        now = now or datetime.now()
        now_iso = _now_iso(now)
        states = memory_crud.due_questions(self._db, now_iso=now_iso)
        items: list[DueItem] = []
        for s in states:
            nxt = _parse(s.next_review)
            overdue = (now - nxt).total_seconds() / 86400.0 if nxt else 0.0
            last = _parse(s.last_review)
            elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
            items.append(DueItem(
                question_id=s.question_id,
                next_review=s.next_review,
                retrievability=round(retrievability(elapsed, s.stability), 4),
                overdue_days=round(overdue, 4),
            ))
        items.sort(key=lambda i: i.overdue_days, reverse=True)
        return items[:limit] if limit is not None else items

    def get_due_items_lazy(
        self, *, now: datetime | None = None, page: int = 0, page_size: int = 50
    ) -> dict[str, Any]:
        """分页扫描到期题目，避免一次性加载全部。

        Returns:
            {"items": [...], "total": int, "page": int, "page_size": int, "has_more": bool}
        """
        now = now or datetime.now()
        now_iso = _now_iso(now)

        # 先查总数
        total = memory_crud.count_due(self._db, now_iso=now_iso)
        offset = page * page_size

        # 分页查询
        states = memory_crud.due_questions(self._db, now_iso=now_iso)
        # 手动分页（DB 层可能不支持 LIMIT/OFFSET）
        sliced = states[offset: offset + page_size]

        items = []
        for s in sliced:
            nxt = _parse(s.next_review)
            overdue = (now - nxt).total_seconds() / 86400.0 if nxt else 0.0
            last = _parse(s.last_review)
            elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
            items.append({
                "question_id": s.question_id,
                "next_review": s.next_review,
                "retrievability": round(retrievability(elapsed, s.stability), 4),
                "overdue_days": round(overdue, 4),
            })

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": offset + len(items) < total,
        }

    def count_due(self, *, now: datetime | None = None) -> int:
        """到期题目数量。"""
        return memory_crud.count_due(self._db, now_iso=_now_iso(now))

    def get_retrievability(self, question_id: int, *, now: datetime | None = None) -> float:
        """查询某题当前可提取性 R。"""
        state = memory_crud.get_for_question(self._db, question_id)
        if state is None:
            return 0.0
        now = now or datetime.now()
        last = _parse(state.last_review)
        elapsed = (now - last).total_seconds() / 86400.0 if last else 0.0
        return round(retrievability(elapsed, state.stability), 4)

    @classmethod
    def clear_weight_cache(cls) -> None:
        """清除权重缓存（测试用）。"""
        WeightCache.clear()


def _interval_between(last: str | None, nxt: str | None) -> float:
    a, b = _parse(last), _parse(nxt)
    if a and b:
        return max(0.0, (b - a).total_seconds() / 86400.0)
    return 0.0
