"""apex-methodology — Project Apex 解题方法论提炼。

从大量题目中提炼解题方法论，总结通用解题思路，从「刷一道题」到「掌握一类题」：
方法识别、方法论提炼、方法对比、解题思维模型、方法论库。本地优先（关键词识别 +
题型/频率/错误分布统计），有 client 时 AI 补充更具体的步骤与技巧。

典型用法::

    from apex_methodology import extract_methodology, compare_methods, MethodologyLibrary
    m = extract_methodology(db, "函数")                 # 提炼方法论
    cmp = compare_methods(db, question_id)              # 多解法对比
    lib = MethodologyLibrary(db); lib.build_and_store("数列")
"""

from __future__ import annotations

from .comparison import compare_methods
from .exceptions import (
    MethodologyError,
    MethodologyNotFoundError,
    NoSolutionsError,
    UnknownMethodError,
)
from .extractor import extract_methodology
from .library import MethodologyLibrary
from .methods import (
    METHOD_CATALOG,
    categorize_method,
    identify_methods,
    method_frequency,
    method_info,
    methods_for_question,
)
from .models import (
    MethodCategory,
    MethodComparison,
    MethodInfo,
    Methodology,
    MethodologyCard,
    MethodUsage,
    SolutionComparison,
    ThinkingModel,
)
from .thinking import (
    THINKING_MODELS,
    get_thinking_model,
    get_thinking_models,
    recommend_thinking_models,
)

__all__ = [
    "METHOD_CATALOG",
    "THINKING_MODELS",
    "MethodCategory",
    "MethodComparison",
    "MethodInfo",
    "MethodUsage",
    "Methodology",
    "MethodologyCard",
    "MethodologyError",
    "MethodologyLibrary",
    "MethodologyNotFoundError",
    "NoSolutionsError",
    "SolutionComparison",
    "ThinkingModel",
    "UnknownMethodError",
    "categorize_method",
    "compare_methods",
    "extract_methodology",
    "get_thinking_model",
    "get_thinking_models",
    "identify_methods",
    "method_frequency",
    "method_info",
    "methods_for_question",
    "recommend_thinking_models",
]

__version__ = "0.1.0"
