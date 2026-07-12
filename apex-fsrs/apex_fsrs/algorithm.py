"""FSRS v5 核心算法。

三变量模型：难度 D、稳定性 S、可提取性 R。
遗忘曲线（幂函数）：R(t, S) = (1 + FACTOR · t/S)^DECAY。
比传统 SM-2 精准度高 30%+。本实现为纯 Python，无第三方数值依赖。
"""

from __future__ import annotations

import math

from .defaults import (
    DECAY,
    DEFAULT_MAX_INTERVAL,
    DEFAULT_PARAMETERS,
    DEFAULT_RETENTION,
    FACTOR,
    MAX_DIFFICULTY,
    MIN_DIFFICULTY,
    MIN_STABILITY,
    NUM_PARAMETERS,
)
from .exceptions import InvalidParametersError, InvalidRatingError
from .models import Card, Rating, SchedulingResult, State


def retrievability(elapsed_days: float, stability: float) -> float:
    """计算可提取性 R（记得住的概率）。

    Args:
        elapsed_days: 距上次复习的天数（≥0）。
        stability: 记忆稳定性 S（>0）。

    Returns:
        R ∈ (0, 1]，t=0 时为 1，随 t 增大而衰减。

    Examples:
        >>> round(retrievability(0, 10), 4)
        1.0
        >>> retrievability(10, 10) < 1.0
        True
    """
    if stability <= 0:
        return 0.0
    elapsed_days = max(0.0, elapsed_days)
    return (1.0 + FACTOR * elapsed_days / stability) ** DECAY


def interval_for_retention(
    stability: float, request_retention: float = DEFAULT_RETENTION,
    *, max_interval: int = DEFAULT_MAX_INTERVAL,
) -> int:
    """由稳定性反解达到目标留存率所需的间隔（天，向下取整，≥1）。

    Args:
        stability: 记忆稳定性 S。
        request_retention: 目标留存率 ∈ (0,1)。
        max_interval: 间隔上限。

    Returns:
        下次复习间隔（天）。
    """
    if not 0 < request_retention < 1:
        raise InvalidParametersError("目标留存率必须在 (0,1) 之间。")
    interval = (stability / FACTOR) * (request_retention ** (1.0 / DECAY) - 1.0)
    return int(max(1, min(round(interval), max_interval)))


class FSRS:
    """FSRS v5 调度器。

    Examples:
        >>> fsrs = FSRS()
        >>> card = fsrs.new_card()
        >>> result = fsrs.review(card, Rating.GOOD, elapsed_days=0)
        >>> result.interval_days >= 1
        True
        >>> result.card.state.value
        'review'
    """

    def __init__(
        self,
        parameters: tuple[float, ...] | list[float] | None = None,
        *,
        request_retention: float = DEFAULT_RETENTION,
        max_interval: int = DEFAULT_MAX_INTERVAL,
    ) -> None:
        """
        Args:
            parameters: 19 个 FSRS 权重，缺省用官方默认。
            request_retention: 目标留存率。
            max_interval: 最大复习间隔（天）。

        Raises:
            InvalidParametersError: 参数数量错误。
        """
        w = tuple(parameters) if parameters is not None else DEFAULT_PARAMETERS
        if len(w) != NUM_PARAMETERS:
            raise InvalidParametersError(
                f"FSRS 需要 {NUM_PARAMETERS} 个参数，得到 {len(w)}。"
            )
        self.w = w
        self.request_retention = request_retention
        self.max_interval = max_interval

    # ---- 初始值 ----

    def init_stability(self, rating: Rating) -> float:
        """首次评分的初始稳定性 S0(G) = w[G-1]。

        FAMILIAR 取 HARD 与 GOOD 的中点。
        """
        if rating == Rating.FAMILIAR:
            return max((self.w[1] + self.w[2]) / 2, MIN_STABILITY)
        if rating == Rating.GOOD:
            return max(self.w[2], MIN_STABILITY)
        if rating == Rating.EASY:
            return max(self.w[3], MIN_STABILITY)
        return max(self.w[rating - 1], MIN_STABILITY)  # AGAIN=w[0], HARD=w[1]

    def init_difficulty(self, rating: Rating) -> float:
        """首次评分的初始难度 D0(G) = w4 - e^(w5·(G-1)) + 1。

        FAMILIAR 使用分数阶指数（rating=2.5），介于 HARD 和 GOOD 之间。
        """
        if rating == Rating.FAMILIAR:
            idx = 2.5  # between HARD(2) and GOOD(3) on original 1-4 scale
        elif rating == Rating.GOOD:
            idx = 3.0  # original GOOD
        elif rating == Rating.EASY:
            idx = 4.0  # original EASY
        else:
            idx = float(rating)  # AGAIN=1.0, HARD=2.0
        d = self.w[4] - math.exp(self.w[5] * (idx - 1.0)) + 1.0
        return self._clamp_difficulty(d)

    # ---- 更新 ----

    def next_difficulty(self, difficulty: float, rating: Rating) -> float:
        """更新难度（线性阻尼 + 向 D0(Easy) 均值回归）。

        FAMILIAR 行为类似 GOOD，但难度下降幅度减半。
        """
        if rating == Rating.FAMILIAR:
            # FAMILIAR: 用户熟悉但未完全掌握，难度微降
            delta = -self.w[6] * 0.5  # 难度下降幅度减半
        else:
            delta = -self.w[6] * (rating - 4)  # AGAIN=1→+3w6, HARD=2→+2w6, GOOD=4→0, EASY=5→-w6
        damped = difficulty + delta * (10.0 - difficulty) / 9.0
        target = self.init_difficulty(Rating.GOOD)  # FAMILIAR 向 Good 回归
        reverted = self.w[7] * target + (1.0 - self.w[7]) * damped
        return self._clamp_difficulty(reverted)

    def next_recall_stability(
        self, difficulty: float, stability: float, r: float, rating: Rating
    ) -> float:
        """答对（HARD/FAMILIAR/GOOD/EASY）后的稳定性增长。"""
        hard_penalty = self.w[15] if rating == Rating.HARD else 1.0
        familiar_bonus = 0.5  # FAMILIAR: 稳定性增长系数减半
        if rating == Rating.FAMILIAR:
            easy_bonus = familiar_bonus
        else:
            easy_bonus = self.w[16] if rating == Rating.EASY else 1.0
        growth = (
            math.exp(self.w[8])
            * (11.0 - difficulty)
            * (stability ** -self.w[9])
            * (math.exp(self.w[10] * (1.0 - r)) - 1.0)
            * hard_penalty
            * easy_bonus
        )
        return max(stability * (1.0 + growth), MIN_STABILITY)

    def next_forget_stability(self, difficulty: float, stability: float, r: float) -> float:
        """答错（Again）后的稳定性（通常显著下降）。"""
        s_forget = (
            self.w[11]
            * (difficulty ** -self.w[12])
            * ((stability + 1.0) ** self.w[13] - 1.0)
            * math.exp(self.w[14] * (1.0 - r))
        )
        return max(min(s_forget, stability), MIN_STABILITY)

    # ---- 调度 ----

    def new_card(self) -> Card:
        """创建一张全新卡片。"""
        return Card(state=State.NEW)

    def review(
        self, card: Card, rating: Rating, *, elapsed_days: float | None = None
    ) -> SchedulingResult:
        """对卡片评分，返回更新后的卡片与下次间隔。

        Args:
            card: 当前卡片。
            rating: 本次评分。
            elapsed_days: 距上次复习的天数；缺省用卡片记录的 scheduled_days。

        Returns:
            :class:`SchedulingResult`。

        Raises:
            InvalidRatingError: 评分非法。
        """
        if not isinstance(rating, Rating):
            try:
                rating = Rating(int(rating))
            except (ValueError, TypeError) as exc:
                raise InvalidRatingError(f"非法评分：{rating!r}。") from exc

        updated = Card(
            stability=card.stability, difficulty=card.difficulty,
            reps=card.reps + 1, lapses=card.lapses,
            state=card.state, last_review=card.last_review,
        )

        if card.is_new:
            # 首次复习。
            r_before = 1.0
            updated.difficulty = self.init_difficulty(rating)
            updated.stability = self.init_stability(rating)
            if rating in (Rating.AGAIN, Rating.FAMILIAR):
                updated.state = State.LEARNING  # FAMILIAR 视为「学习中」，不走再学习
            else:
                updated.state = State.REVIEW
            if rating == Rating.AGAIN:
                updated.lapses += 1
        else:
            t = card.scheduled_days if elapsed_days is None else elapsed_days
            t = max(0.0, t)
            r_before = retrievability(t, card.stability)
            updated.difficulty = self.next_difficulty(card.difficulty, rating)
            if rating == Rating.AGAIN:
                updated.stability = self.next_forget_stability(
                    card.difficulty, card.stability, r_before
                )
                updated.lapses += 1
                updated.state = State.RELEARNING
            else:
                # HARD / FAMILIAR / GOOD / EASY 都计入稳定性增长
                updated.stability = self.next_recall_stability(
                    card.difficulty, card.stability, r_before, rating
                )
                updated.state = State.REVIEW

        interval = interval_for_retention(
            updated.stability, self.request_retention, max_interval=self.max_interval
        )
        updated.scheduled_days = interval
        updated.elapsed_days = 0.0
        return SchedulingResult(
            card=updated, interval_days=interval,
            retrievability_before=round(r_before, 6), rating=rating,
        )

    def preview(self, card: Card) -> dict[Rating, int]:
        """预览四种评分各自的下次间隔（天），用于 UI 展示。"""
        return {
            rating: self.review(
                Card(**{f.name: getattr(card, f.name) for f in _card_fields()}),
                rating,
            ).interval_days
            for rating in Rating
        }

    @staticmethod
    def _clamp_difficulty(value: float) -> float:
        return max(MIN_DIFFICULTY, min(MAX_DIFFICULTY, value))


def _card_fields():
    from dataclasses import fields

    return fields(Card)
