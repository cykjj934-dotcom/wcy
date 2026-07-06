"""apex-fsrs 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum


class Rating(IntEnum):
    """四级评分（FSRS 标准）。

    与 UI 的「黑/红/橙/绿」四色一一对应：
    AGAIN(完全忘记/黑)、HARD(犹豫/红)、GOOD(答对/橙)、EASY(轻松/绿)。
    """

    AGAIN = 1
    HARD = 2
    GOOD = 3
    EASY = 4

    @classmethod
    def from_score(cls, score: int) -> "Rating":
        """把 0-3 分（完全忘记/有印象/犹豫答对/轻松答对）映射为 Rating。"""
        mapping = {0: cls.AGAIN, 1: cls.HARD, 2: cls.GOOD, 3: cls.EASY}
        if score not in mapping:
            from .exceptions import InvalidRatingError

            raise InvalidRatingError(f"评分必须是 0-3，得到 {score}。")
        return mapping[score]


class State(str, Enum):
    """记忆卡片状态。"""

    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


@dataclass(slots=True)
class Card:
    """一张记忆卡片的 FSRS 状态。"""

    stability: float = 0.0
    difficulty: float = 0.0
    elapsed_days: float = 0.0  # 距上次复习的天数
    scheduled_days: float = 0.0  # 上次安排的间隔
    reps: int = 0  # 复习次数
    lapses: int = 0  # 遗忘次数
    state: State = State.NEW
    last_review: str | None = None  # ISO 时间
    due: str | None = None  # 下次到期 ISO 时间

    @property
    def is_new(self) -> bool:
        return self.state is State.NEW or self.reps == 0


@dataclass(slots=True)
class SchedulingResult:
    """一次评分后的调度结果。"""

    card: Card
    interval_days: float  # 下次复习间隔（天）
    retrievability_before: float  # 复习前的可提取性
    rating: Rating


@dataclass(slots=True)
class ReviewLog:
    """一条复习日志（用于参数优化）。"""

    rating: Rating
    elapsed_days: float  # 复习时距上次的天数
    stability_before: float
    difficulty_before: float
