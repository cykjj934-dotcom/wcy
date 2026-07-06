"""apex-mistakes — Project Apex 错题本系统。

自动归集错题、识别错误类型、追踪掌握程度、分析薄弱点、针对性练习，
确保错题不再错。

典型用法::

    from apex_mistakes import MistakeBook, get_mistake_practice
    book = MistakeBook(db)
    for entry in book.get_mistakes():
        print(entry.question_id, entry.mastery.value, entry.wrong_count)
"""

from __future__ import annotations

from .analysis import (
    get_weak_points,
    high_frequency_mistakes,
    mistake_stats,
)
from .collector import (
    HIGH_FREQUENCY_THRESHOLD,
    MistakeStore,
    compute_severity,
    error_types,
    is_high_frequency,
    last_wrong_at,
    mistake_question_ids,
    wrong_count,
)
from .exceptions import (
    InvalidPracticeModeError,
    MistakeError,
    MistakeNotFoundError,
)
from .manager import MistakeBook, MistakeFilter
from .mastery import (
    MASTERED_THRESHOLD,
    consecutive_correct,
    is_mastered,
    mastery_level,
    question_mastery,
)
from .models import (
    MasteryLevel,
    MistakeEntry,
    MistakeStats,
    MistakeType,
    Severity,
    WeakPoint,
)
from .practice import PracticeMode, get_mistake_practice, record_practice_result

__all__ = [
    "HIGH_FREQUENCY_THRESHOLD",
    "InvalidPracticeModeError",
    "MASTERED_THRESHOLD",
    "MasteryLevel",
    "MistakeBook",
    "MistakeEntry",
    "MistakeError",
    "MistakeFilter",
    "MistakeNotFoundError",
    "MistakeStats",
    "MistakeStore",
    "MistakeType",
    "PracticeMode",
    "Severity",
    "WeakPoint",
    "compute_severity",
    "consecutive_correct",
    "error_types",
    "get_mistake_practice",
    "get_weak_points",
    "high_frequency_mistakes",
    "is_high_frequency",
    "is_mastered",
    "last_wrong_at",
    "mastery_level",
    "mistake_question_ids",
    "mistake_stats",
    "question_mastery",
    "record_practice_result",
    "wrong_count",
]

__version__ = "0.1.0"
