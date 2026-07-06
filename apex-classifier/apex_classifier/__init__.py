"""apex-classifier — Project Apex 自动归类引擎。

本地规则快速分类（离线，约 70%）+ AI 深度校准（联网，约 95%）的混合策略：
自动分类、知识点提取、自动打标签、自动发现关联、质量评估、批量归类。

典型用法::

    from apex_classifier import classify, auto_classify_one, batch_classify
    r = classify("求函数 f(x)=x^3 的导数并讨论单调性")   # 本地分类
    full = auto_classify_one("...", client)              # 全套归类（含 AI 校准）
"""

from __future__ import annotations

from .auto_link import auto_link, discover_links
from .auto_tag import apply_tags, extract_methods, generate_tags
from .batch import BatchItem, auto_classify_one, batch_classify
from .classifier import (
    classify,
    classify_local,
    classify_with_ai,
    estimate_difficulty,
)
from .exceptions import (
    AICalibrationError,
    ClassificationError,
    ClassifierError,
)
from .knowledge import extract_knowledge_local, extract_knowledge_points
from .models import (
    AutoClassifyResult,
    CategoryScore,
    ClassificationResult,
    ClassifySource,
    ClassifyStatus,
    KnowledgePoint,
    QualityAssessment,
    TagSuggestion,
)
from .quality import assess_quality, assess_quality_local
from .rules import all_categories

__all__ = [
    "AICalibrationError",
    "AutoClassifyResult",
    "BatchItem",
    "CategoryScore",
    "ClassificationError",
    "ClassificationResult",
    "ClassifierError",
    "ClassifySource",
    "ClassifyStatus",
    "KnowledgePoint",
    "QualityAssessment",
    "TagSuggestion",
    "all_categories",
    "apply_tags",
    "assess_quality",
    "assess_quality_local",
    "auto_classify_one",
    "auto_link",
    "batch_classify",
    "classify",
    "classify_local",
    "classify_with_ai",
    "discover_links",
    "estimate_difficulty",
    "extract_knowledge_local",
    "extract_knowledge_points",
    "extract_methods",
    "generate_tags",
]

__version__ = "0.1.0"
