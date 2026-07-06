"""费曼输出记录与追踪。

把每次费曼输出记录持久化到 ``system_config``（键 ``feynman:records``，JSON 列表，不改
schema），并提供得分趋势、五维雷达数据、薄弱维度识别与 XP 累计统计。
"""

from __future__ import annotations

import json
from collections.abc import Callable

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_logger import get_logger

from .models import DIMENSIONS, FeynmanFeedback, FeynmanRecord

_logger = get_logger("apex.feynman")

_RECORDS_KEY = "feynman:records"


def _default_clock() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FeynmanRecorder:
    """费曼记录的持久化与统计。"""

    def __init__(self, db: Database, *, clock: Callable[[], str] = _default_clock) -> None:
        """
        Args:
            db: 数据库。
            clock: 时间戳生成函数（测试可注入确定性时钟）。
        """
        self.db = db
        self._clock = clock

    def record(
        self,
        question_id: int | None,
        feedback: FeynmanFeedback,
        *,
        created_at: str | None = None,
    ) -> FeynmanRecord:
        """记录一次费曼输出并持久化，返回 :class:`FeynmanRecord`。"""
        rec = FeynmanRecord.from_feedback(
            question_id, feedback, created_at=created_at or self._clock()
        )
        records = self._load()
        records.append(rec.to_dict())
        reviews_crud.set_config(self.db, _RECORDS_KEY, json.dumps(records, ensure_ascii=False))
        _logger.info("记录费曼输出：题 %s 总分 %.0f", question_id, rec.total)
        return rec

    def get_records(self, question_id: int | None = None) -> list[FeynmanRecord]:
        """读取费曼记录（可按题目过滤），按时间顺序。"""
        records = [FeynmanRecord.from_dict(d) for d in self._load()]
        if question_id is not None:
            records = [r for r in records if r.question_id == question_id]
        return records

    def score_trend(self, question_id: int | None = None) -> list[tuple[str, float]]:
        """得分趋势：``[(时间戳, 总分), ...]``。"""
        return [(r.created_at, r.total) for r in self.get_records(question_id)]

    @staticmethod
    def radar_data(source: FeynmanRecord | FeynmanFeedback) -> dict[str, float]:
        """五维雷达图数据（维度名 → 分数）。"""
        if isinstance(source, FeynmanFeedback):
            return source.score.as_mapping()
        return {
            "准确性": source.accuracy,
            "完整性": source.completeness,
            "清晰度": source.clarity,
            "简洁性": source.conciseness,
            "深度理解": source.depth,
        }

    def dimension_averages(self, question_id: int | None = None) -> dict[str, float]:
        """各维度历史平均分（薄弱维度分析基础）。"""
        records = self.get_records(question_id)
        if not records:
            return {dim: 0.0 for dim in DIMENSIONS}
        totals = {dim: 0.0 for dim in DIMENSIONS}
        for r in records:
            data = self.radar_data(r)
            for dim in DIMENSIONS:
                totals[dim] += data[dim]
        n = len(records)
        return {dim: round(totals[dim] / n, 1) for dim in DIMENSIONS}

    def weak_dimensions(
        self, question_id: int | None = None, *, limit: int = 2
    ) -> list[str]:
        """识别历史最薄弱的若干维度。"""
        averages = self.dimension_averages(question_id)
        if not any(averages.values()):
            return []
        ordered = sorted(averages.items(), key=lambda kv: kv[1])
        return [dim for dim, _ in ordered[:limit]]

    def total_xp(self, question_id: int | None = None) -> float:
        """累计费曼 XP。"""
        return round(sum(r.xp for r in self.get_records(question_id)), 1)

    def count(self, question_id: int | None = None) -> int:
        """费曼输出次数。"""
        return len(self.get_records(question_id))

    # ---- 内部 ----

    def _load(self) -> list[dict]:
        raw = reviews_crud.get_config(self.db, _RECORDS_KEY)
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []
