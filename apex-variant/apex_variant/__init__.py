"""apex-variant — Project Apex 变式题引擎（纯本地策略版）。

不是简单改数字，而是针对用户出错的具体易错逻辑，靶向生成考点同源的变式题。
错因分析（apex-math 本地 diagnose）→ 策略模板生成 → 数学等价去重，全程本地
规则，确定性、瞬时、零模型开销。（原 AI 三重审核管线已裁撤——纯 Ollama 架构下
现场变式由 apex-web 的 AI 出题模块负责，本包专注瞬时本地兜底。）

典型用法::

    from apex_variant import analyze_error_cause, local_generate
    cause = analyze_error_cause(content, user_answer="2", correct_answer="±2")
    variants = local_generate(cause, content, 3)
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
from .ast_mutant import generate_ast_variants
from .mutant_strategies import STRATEGIES, MutantStrategy, get_strategy, local_generate

__all__ = [
    "STRATEGIES",
    "ErrorCause",
    "GenerationError",
    "GenerationResult",
    "MutantStrategy",
    "NoValidVariantError",
    "PipelineStats",
    "SolveCheck",
    "StrategyNotFoundError",
    "VariantCandidate",
    "VariantError",
    "VariantGrade",
    "VariantQuality",
    "VariantQuestionNotFoundError",
    "VariantType",
    "analyze_error_cause",
    "answer_equivalent",
    "dedup_candidates",
    "get_strategy",
    "is_duplicate",
    "generate_ast_variants",
    "local_generate",
    "map_error_to_variant_type",
    "similarity_score",
    "structural_equivalence",
    "text_similarity",
]

__version__ = "0.3.0"
