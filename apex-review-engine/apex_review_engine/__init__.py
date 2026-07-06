"""apex-review-engine — Project Apex 复盘引擎。

将零散错题梳理成系统化解题方法论的复盘引擎：周/月/季度周期性复盘、个人避坑手册、
三维动态知识图谱、薄弱点自动推送、方法论提炼。数据驱动、每条建议都具体可执行。

典型用法::

    from apex_review_engine import generate_weekly_review, render_handbook_markdown
    review = generate_weekly_review(db, client=client)        # client 可为 None
    print(render_handbook_markdown(review.handbook))
"""

from __future__ import annotations

from .exceptions import InvalidPeriodError, ReviewEngineError, ReviewNotFoundError
from .knowledge_graph import (
    build_mastery_graph,
    graph_summary,
    graph_with_pushes,
    render_graph_html,
    render_graph_mermaid,
    save_graph_html,
    weak_nodes,
)
from .methodology import extract_period_methodology
from .mistake_book import (
    compute_mastery_changes,
    generate_handbook,
    render_handbook_markdown,
)
from .models import (
    FrequentError,
    Handbook,
    MasteryChange,
    Overview,
    Period,
    PeriodType,
    ReviewResult,
    TrendPoint,
    WeakPointPush,
)
from .monthly import (
    generate_monthly_review,
    get_monthly_history,
    latest_monthly,
    submit_monthly_job,
)
from .quarterly import (
    generate_quarterly_review,
    get_quarterly_history,
    submit_quarterly_job,
)
from .statistics import (
    compute_overview,
    error_frequency,
    mastery_snapshot,
    period_attempts,
)
from .weak_point import (
    analyze_weak_points,
    mastery_level,
    push_for_weak_points,
    recommend_path,
)
from .weekly import (
    generate_weekly_review,
    get_weekly_history,
    latest_weekly,
    submit_weekly_job,
)

__all__ = [
    "FrequentError",
    "Handbook",
    "InvalidPeriodError",
    "MasteryChange",
    "Overview",
    "Period",
    "PeriodType",
    "ReviewEngineError",
    "ReviewNotFoundError",
    "ReviewResult",
    "TrendPoint",
    "WeakPointPush",
    "analyze_weak_points",
    "build_mastery_graph",
    "compute_mastery_changes",
    "compute_overview",
    "error_frequency",
    "extract_period_methodology",
    "generate_handbook",
    "generate_monthly_review",
    "generate_quarterly_review",
    "generate_weekly_review",
    "get_monthly_history",
    "get_quarterly_history",
    "get_weekly_history",
    "graph_summary",
    "graph_with_pushes",
    "latest_monthly",
    "latest_weekly",
    "mastery_level",
    "mastery_snapshot",
    "period_attempts",
    "push_for_weak_points",
    "recommend_path",
    "render_graph_html",
    "render_graph_mermaid",
    "render_handbook_markdown",
    "save_graph_html",
    "submit_monthly_job",
    "submit_quarterly_job",
    "submit_weekly_job",
    "weak_nodes",
]

__version__ = "0.1.0"
