"""FSRS 参数优化。

基于用户的逐卡复习序列，用坐标下降最小化「预测可提取性 vs 实际是否记住」
的二元对数损失，得到个性化参数。纯 Python 实现（无需 torch），适合本地小样本
增量优化；样本越多越准。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from apex_db import Database

from .algorithm import FSRS, retrievability
from .defaults import DEFAULT_PARAMETERS, DEFAULT_RETENTION, NUM_PARAMETERS
from .exceptions import OptimizationError
from .models import Rating

# 单卡复习序列：[(rating, elapsed_days), ...]
CardSequence = list[tuple[Rating, float]]

_EPS = 1e-6
# 参数下界（避免非法取值，如 exp 溢出或负稳定性）。
_LOWER = 0.0
_UPPER = 30.0


@dataclass(slots=True)
class OptimizeResult:
    """优化结果。"""

    parameters: tuple[float, ...]
    loss_before: float
    loss_after: float
    sample_count: int

    @property
    def improved(self) -> bool:
        return self.loss_after < self.loss_before


def compute_loss(
    parameters: tuple[float, ...],
    sequences: list[CardSequence],
    *,
    request_retention: float = DEFAULT_RETENTION,
) -> float:
    """计算给定参数在复习序列上的平均二元对数损失。

    Args:
        parameters: 19 个 FSRS 权重。
        sequences: 逐卡复习序列。
        request_retention: 目标留存率。

    Returns:
        平均对数损失（越小越好）。
    """
    fsrs = FSRS(parameters, request_retention=request_retention)
    total_loss = 0.0
    count = 0
    for seq in sequences:
        card = fsrs.new_card()
        for i, (rating, elapsed) in enumerate(seq):
            if i > 0:  # 首次复习无历史预测，跳过损失累计
                p = retrievability(elapsed, card.stability)
                p = min(1.0 - _EPS, max(_EPS, p))
                y = 0.0 if rating == Rating.AGAIN else 1.0
                total_loss += -(y * math.log(p) + (1.0 - y) * math.log(1.0 - p))
                count += 1
            card = fsrs.review(card, rating, elapsed_days=elapsed).card
    return total_loss / count if count else 0.0


def optimize(
    sequences: list[CardSequence],
    *,
    init_parameters: tuple[float, ...] | None = None,
    request_retention: float = DEFAULT_RETENTION,
    rounds: int = 4,  # 从 2 提升到 4 轮，每轮步长减半，收敛更精确
    min_samples: int = 8,
) -> OptimizeResult:
    """坐标下降优化 FSRS 参数。

    Args:
        sequences: 逐卡复习序列（至少含若干次「非首次」复习）。
        init_parameters: 初始参数，缺省官方默认。
        request_retention: 目标留存率。
        rounds: 坐标下降轮数。
        min_samples: 最少有效复习样本数。

    Returns:
        :class:`OptimizeResult`。

    Raises:
        OptimizationError: 样本不足。
    """
    samples = sum(max(0, len(s) - 1) for s in sequences)
    if samples < min_samples:
        raise OptimizationError(
            f"样本不足（{samples} < {min_samples}），无法可靠优化。\n"
            f"修复建议：积累更多复习记录后再优化（默认每 100 次作答优化一次）。"
        )

    params = list(init_parameters or DEFAULT_PARAMETERS)
    loss_before = compute_loss(tuple(params), sequences, request_retention=request_retention)
    best_loss = loss_before

    step = 0.5
    for _ in range(rounds):
        for i in range(NUM_PARAMETERS):
            for delta in (step, -step):
                candidate = list(params)
                candidate[i] = min(_UPPER, max(_LOWER, candidate[i] + delta))
                try:
                    loss = compute_loss(
                        tuple(candidate), sequences, request_retention=request_retention
                    )
                except (ValueError, OverflowError):
                    continue
                if loss < best_loss - 1e-9:
                    best_loss = loss
                    params = candidate
        step *= 0.5  # 逐轮收敛

    return OptimizeResult(
        parameters=tuple(round(p, 6) for p in params),
        loss_before=round(loss_before, 6),
        loss_after=round(best_loss, 6),
        sample_count=samples,
    )


def build_sequences_from_db(db: Database) -> list[CardSequence]:
    """从 attempts 表构建逐卡复习序列（按题分组，按时间排序）。

    评分映射：rating 字段 again/hard/good/easy → Rating；缺失时按 is_correct 推断。
    elapsed_days 由相邻作答的时间差得到。
    """
    rating_map = {
        "again": Rating.AGAIN, "hard": Rating.HARD,
        "good": Rating.GOOD, "easy": Rating.EASY,
    }
    rows = db.query_all(
        "SELECT question_id, is_correct, rating, created_at FROM attempts "
        "ORDER BY question_id, created_at"
    )
    grouped: dict[int, list[tuple[Rating, datetime | None]]] = {}
    for r in rows:
        rating = rating_map.get(
            (r["rating"] or "").lower(),
            Rating.GOOD if r["is_correct"] else Rating.AGAIN,
        )
        ts = None
        try:
            ts = datetime.fromisoformat(r["created_at"]) if r["created_at"] else None
        except ValueError:
            ts = None
        grouped.setdefault(int(r["question_id"]), []).append((rating, ts))

    sequences: list[CardSequence] = []
    for entries in grouped.values():
        seq: CardSequence = []
        prev_ts: datetime | None = None
        for rating, ts in entries:
            if prev_ts and ts:
                elapsed = max(0.0, (ts - prev_ts).total_seconds() / 86400.0)
            else:
                elapsed = 0.0
            seq.append((rating, elapsed))
            prev_ts = ts or prev_ts
        sequences.append(seq)
    return sequences
