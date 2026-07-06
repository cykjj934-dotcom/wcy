"""apex-variant — Project Apex 高质量变式题多重审核引擎。

不是简单改数字，而是针对用户出错的具体易错逻辑，靶向生成题干场景完全不同、考点
同源的异构变式题。三重审核闭环（出题人 → SymPy 求解器 → 打磨官）+ 数学等价去重 +
质量分级，确保每道变式都是好题。能本地算的绝不调 AI，无网络也可用。

典型用法::

    from apex_variant import VariantGenerator
    gen = VariantGenerator(db, client=client)              # client 可为 None（本地兜底）
    result = gen.generate_variants(question_id, error_type="定义域错误", count=3)
    for v, q in zip(result.variants, result.qualities):
        print(v.content, q.grade.value, q.similarity_score)
"""

from __future__ import annotations

from .dedup import (
    answer_equivalent,
    dedup_candidates,
    is_duplicate,
    similarity_score,
    structural_equivalence,
    text_similarity,
)
from .error_analyzer import analyze_error_cause, map_error_to_variant_type
from .exceptions import (
    GenerationError,
    NoValidVariantError,
    StrategyNotFoundError,
    VariantError,
    VariantQuestionNotFoundError,
)
from .generator import VariantGenerator
from .models import (
    ErrorCause,
    GenerationResult,
    PipelineStats,
    SolveCheck,
    VariantCandidate,
    VariantGrade,
    VariantQuality,
    VariantType,
)
from .multi_agent import MultiAgentPipeline, SymPySolver
from .mutant_strategies import STRATEGIES, MutantStrategy, get_strategy, local_generate
from .quality_check import check_variant_quality, grade_for_similarity

__all__ = [
    "STRATEGIES",
    "ErrorCause",
    "GenerationError",
    "GenerationResult",
    "MultiAgentPipeline",
    "MutantStrategy",
    "NoValidVariantError",
    "PipelineStats",
    "SolveCheck",
    "StrategyNotFoundError",
    "SymPySolver",
    "VariantCandidate",
    "VariantError",
    "VariantGenerator",
    "VariantGrade",
    "VariantQuality",
    "VariantQuestionNotFoundError",
    "VariantType",
    "analyze_error_cause",
    "answer_equivalent",
    "check_variant_quality",
    "dedup_candidates",
    "get_strategy",
    "grade_for_similarity",
    "is_duplicate",
    "local_generate",
    "map_error_to_variant_type",
    "similarity_score",
    "structural_equivalence",
    "text_similarity",
]

__version__ = "0.1.0"
