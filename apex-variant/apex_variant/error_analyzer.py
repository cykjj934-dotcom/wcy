"""错因分析：把用户的具体错误映射为靶向变式类型。

优先复用 apex-math 的 ``diagnose`` 做本地错误诊断（零成本），再按「错因→变式策略」
表映射到 :class:`VariantType`。无诊断信息时退化为概念角度变式。
"""

from __future__ import annotations

from apex_math import ErrorType, diagnose
from apex_math.exceptions import MathError

from .models import ErrorCause, VariantType

# apex-math ErrorType（中文值）→ 靶向变式类型。
_ERROR_TO_VARIANT: dict[str, VariantType] = {
    ErrorType.FORMULA.value: VariantType.FORMULA_SCENE,
    ErrorType.DOMAIN.value: VariantType.DOMAIN_TRAP,
    ErrorType.CALCULATION.value: VariantType.COMPUTE_COMPLEXITY,
    ErrorType.CONCEPT.value: VariantType.CONCEPT_ANGLE,
    ErrorType.METHOD_CHOICE.value: VariantType.METHOD_SWITCH,
    # 逻辑跳跃 / 隐含假设 多与分类讨论不全相关。
    ErrorType.LOGIC_GAP.value: VariantType.CLASSIFICATION_DIM,
    ErrorType.HIDDEN_ASSUMPTION.value: VariantType.CLASSIFICATION_DIM,
    ErrorType.CIRCULAR.value: VariantType.CONCEPT_ANGLE,
}

# 额外的中文别名（来自错题本/人工标注，未必与 apex-math 完全一致）。
_ALIAS_TO_VARIANT: dict[str, VariantType] = {
    "公式记错": VariantType.FORMULA_SCENE,
    "公式错": VariantType.FORMULA_SCENE,
    "定义域遗漏": VariantType.DOMAIN_TRAP,
    "定义域错误": VariantType.DOMAIN_TRAP,
    "分类讨论不全": VariantType.CLASSIFICATION_DIM,
    "分类错": VariantType.CLASSIFICATION_DIM,
    "计算错误": VariantType.COMPUTE_COMPLEXITY,
    "计算错": VariantType.COMPUTE_COMPLEXITY,
    "粗心": VariantType.COMPUTE_COMPLEXITY,
    "概念混淆": VariantType.CONCEPT_ANGLE,
    "概念错": VariantType.CONCEPT_ANGLE,
    "方法选择不当": VariantType.METHOD_SWITCH,
    "思路错": VariantType.METHOD_SWITCH,
    "审题错": VariantType.DOMAIN_TRAP,
}


def map_error_to_variant_type(error_type: str) -> VariantType:
    """把错误类型名映射为靶向变式类型。

    Args:
        error_type: 错误类型中文名（apex-math ErrorType 值或错题本别名）。

    Returns:
        对应的 :class:`VariantType`；无法识别时返回概念角度变式。

    Examples:
        >>> map_error_to_variant_type("定义域错误") is VariantType.DOMAIN_TRAP
        True
    """
    name = (error_type or "").strip()
    if name in _ERROR_TO_VARIANT:
        return _ERROR_TO_VARIANT[name]
    if name in _ALIAS_TO_VARIANT:
        return _ALIAS_TO_VARIANT[name]
    return VariantType.CONCEPT_ANGLE


def analyze_error_cause(
    problem_content: str,
    *,
    error_type: str | None = None,
    user_answer: str = "",
    correct_answer: str = "",
    knowledge_points: list[str] | None = None,
    detail: str = "",
) -> ErrorCause:
    """分析用户出错的核心易错逻辑点，给出靶向变式建议。

    若未显式给出 ``error_type``，且同时提供了用户答案与正确答案，则调用 apex-math
    的本地 ``diagnose`` 推断错误类型（不调用 AI）。

    Args:
        problem_content: 原题文本。
        error_type: 已知错误类型中文名（可选，优先使用）。
        user_answer: 用户作答（用于本地诊断）。
        correct_answer: 标准答案（用于本地诊断）。
        knowledge_points: 涉及知识点。
        detail: 错误细节描述。

    Returns:
        :class:`ErrorCause`，含错误类型、变式类型、置信度等。

    Examples:
        >>> c = analyze_error_cause("求定义域", error_type="定义域错误")
        >>> c.variant_type is VariantType.DOMAIN_TRAP
        True
    """
    kps = list(knowledge_points or [])
    resolved_type = (error_type or "").strip()
    confidence = 0.8 if resolved_type else 0.5
    resolved_detail = detail

    if not resolved_type and user_answer and correct_answer:
        try:
            diag = diagnose(user_answer, correct_answer)
            resolved_type = diag.error_type.value
            # 本地诊断成功（识别出确切类型）置信度较高，UNKNOWN 则偏低。
            confidence = 0.75 if diag.error_type is not ErrorType.UNKNOWN else 0.4
            resolved_detail = resolved_detail or diag.detail
        except MathError:
            resolved_type = ErrorType.UNKNOWN.value

    if not resolved_type:
        resolved_type = ErrorType.UNKNOWN.value

    return ErrorCause(
        error_type=resolved_type,
        detail=resolved_detail,
        variant_type=map_error_to_variant_type(resolved_type),
        knowledge_points=kps,
        confidence=round(confidence, 3),
    )
