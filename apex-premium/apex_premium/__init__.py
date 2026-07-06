"""apex-premium — Project Apex 好题典藏系统。

精品题目深度分析、沉淀高质量题目资源，建立好题库用于深度学习与复习。

典型用法::

    from apex_premium import PremiumManager, analyze_premium, get_premium_library
    mgr = PremiumManager(db)
    mgr.mark_premium(1, rating=5, premium_type=PremiumType.CLASSIC)
    analysis = analyze_premium(db, 1, client)   # AI 深度分析
"""

from __future__ import annotations

from .analysis import (
    analyze_premium,
    get_analysis,
    has_analysis,
    save_analysis,
)
from .exceptions import (
    AnalysisNotFoundError,
    ExportError,
    NotPremiumError,
    PremiumError,
)
from .export import (
    export_analysis_report,
    export_markdown,
    export_word,
    question_markdown,
    save_markdown,
)
from .library import PremiumDetail, get_premium_detail, get_premium_library
from .manager import AUTO_QUALITY_THRESHOLD, PremiumManager, PremiumStore
from .models import (
    PremiumAnalysis,
    PremiumEntry,
    PremiumFilter,
    PremiumStats,
    PremiumType,
)
from .stats import get_premium_stats

__all__ = [
    "AUTO_QUALITY_THRESHOLD",
    "AnalysisNotFoundError",
    "ExportError",
    "NotPremiumError",
    "PremiumAnalysis",
    "PremiumDetail",
    "PremiumEntry",
    "PremiumError",
    "PremiumFilter",
    "PremiumManager",
    "PremiumStats",
    "PremiumStore",
    "PremiumType",
    "analyze_premium",
    "export_analysis_report",
    "export_markdown",
    "export_word",
    "get_analysis",
    "get_premium_detail",
    "get_premium_library",
    "get_premium_stats",
    "has_analysis",
    "question_markdown",
    "save_analysis",
    "save_markdown",
]

__version__ = "0.1.0"
