"""apex-fsrs — Project Apex FSRS v5 记忆算法。

三变量模型（难度 D / 稳定性 S / 可提取性 R），在遗忘临界点安排复习，
记忆效率比传统 SM-2 高 30%+。含复习调度、多维记忆分析与参数优化。

典型用法::

    from apex_fsrs import FSRS, Rating
    fsrs = FSRS()
    card = fsrs.new_card()
    result = fsrs.review(card, Rating.GOOD)
    print(result.interval_days, result.card.stability)
"""

from __future__ import annotations

from .algorithm import FSRS, interval_for_retention, retrievability
from .defaults import (
    DEFAULT_PARAMETERS,
    DEFAULT_RETENTION,
    NUM_PARAMETERS,
)
from .exceptions import (
    FSRSError,
    InvalidParametersError,
    InvalidRatingError,
    OptimizationError,
)
from .models import Card, Rating, ReviewLog, SchedulingResult, State
from .optimizer import (
    OptimizeResult,
    build_sequences_from_db,
    compute_loss,
    optimize,
)
from .scheduler import DueItem, ReviewScheduler, WeightCache
from .stats import (
    MasteryEntry,
    category_mastery,
    due_forecast,
    forgetting_curve,
    knowledge_mastery,
    memory_health,
    method_mastery,
    question_current_r,
    weak_knowledge_top,
)

__all__ = [
    "Card",
    "DEFAULT_PARAMETERS",
    "DEFAULT_RETENTION",
    "DueItem",
    "FSRS",
    "FSRSError",
    "InvalidParametersError",
    "InvalidRatingError",
    "MasteryEntry",
    "NUM_PARAMETERS",
    "OptimizationError",
    "OptimizeResult",
    "Rating",
    "ReviewLog",
    "ReviewScheduler",
    "SchedulingResult",
    "State",
    "WeightCache",
    "build_sequences_from_db",
    "category_mastery",
    "compute_loss",
    "due_forecast",
    "forgetting_curve",
    "interval_for_retention",
    "knowledge_mastery",
    "memory_health",
    "method_mastery",
    "optimize",
    "question_current_r",
    "retrievability",
    "weak_knowledge_top",
]

__version__ = "0.2.0"  # v5.4: FAMILIAR rating added
