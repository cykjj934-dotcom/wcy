"""apex-achievements — Project Apex 成就系统。

30+ 成就（连胜/题量/分类精通/质量/探索/稀有），自动检测解锁，稀有度分级奖励。

典型用法::

    from apex_achievements import AchievementTracker
    tracker = AchievementTracker(db)
    tracker.seed()
    ctx = tracker.build_context(feynman_count=20)
    newly = tracker.check_and_unlock(ctx)
"""

from __future__ import annotations

from .definitions import ACHIEVEMENTS, all_achievements, by_category, get_definition
from .exceptions import (
    AchievementError,
    AchievementNotFoundError,
    InvalidConditionError,
)
from .models import (
    RARITY_XP,
    AchievementDef,
    AchievementProgress,
    Rarity,
    UnlockResult,
)
from .rewards import reward_for, total_possible_xp
from .tracker import AchievementTracker

__all__ = [
    "ACHIEVEMENTS",
    "AchievementDef",
    "AchievementError",
    "AchievementNotFoundError",
    "AchievementProgress",
    "AchievementTracker",
    "InvalidConditionError",
    "RARITY_XP",
    "Rarity",
    "UnlockResult",
    "all_achievements",
    "by_category",
    "get_definition",
    "reward_for",
    "total_possible_xp",
]

__version__ = "0.2.0"  # v5.4: concept mastery achievements
