"""错误类型智能识别。

自动分析用户作答，区分错误类型，给出针对性引导所需的信息。识别手段（本地优先）：

1. 逐行 SymPy 校验（``check_steps``）定位代数错误位置。
2. 答案等价判定（``check_equivalence``）判断对错。
3. 错误诊断（``diagnose``）推断错误类型。
4. 可选 AI 语义分析（概念/方法类错误，本地无法判定时）。
"""

from __future__ import annotations

import re
from typing import Any

from apex_deepseek import ChatMessage, DeepSeekClient, Problem, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger
from apex_math import ErrorType, StepStatus, check_equivalence, check_steps, diagnose
from apex_math.exceptions import MathError

from .models import ErrorAnalysis, SocraticErrorType

_logger = get_logger("apex.socrates")

# apex-math ErrorType → 苏格拉底错误类型。
_MATH_TO_SOCRATIC: dict[ErrorType, SocraticErrorType] = {
    ErrorType.CALCULATION: SocraticErrorType.CALCULATION_SLIP,
    ErrorType.FORMULA: SocraticErrorType.FORMULA_ERROR,
    ErrorType.CONCEPT: SocraticErrorType.CONCEPT_CONFUSION,
    ErrorType.DOMAIN: SocraticErrorType.CONCEPT_CONFUSION,
    ErrorType.METHOD_CHOICE: SocraticErrorType.METHOD_IMPROPER,
    ErrorType.LOGIC_GAP: SocraticErrorType.METHOD_IMPROPER,
    ErrorType.CIRCULAR: SocraticErrorType.METHOD_IMPROPER,
    ErrorType.HIDDEN_ASSUMPTION: SocraticErrorType.CONCEPT_CONFUSION,
    ErrorType.NONE: SocraticErrorType.CORRECT,
    ErrorType.UNKNOWN: SocraticErrorType.UNKNOWN,
}

# 各错误类型的建议起始提示层级（数字越大越具体）。
_HINT_LEVEL_BY_TYPE: dict[SocraticErrorType, int] = {
    SocraticErrorType.CALCULATION_SLIP: 1,
    SocraticErrorType.FORMULA_ERROR: 2,
    SocraticErrorType.METHOD_IMPROPER: 2,
    SocraticErrorType.CONCEPT_CONFUSION: 3,
    SocraticErrorType.NO_IDEA: 1,
    SocraticErrorType.UNKNOWN: 2,
    SocraticErrorType.CORRECT: 1,
}

_VALID_TYPE_NAMES = {t.value: t for t in SocraticErrorType}

_MATH_OP = re.compile(r"[0-9=+\-*/^()<>]")
_CJK = re.compile(r"[一-鿿]")


def map_math_error(error_type: ErrorType) -> SocraticErrorType:
    """把 apex-math 的错误类型映射为苏格拉底错误类型。"""
    return _MATH_TO_SOCRATIC.get(error_type, SocraticErrorType.UNKNOWN)


def looks_algebraic(text: str) -> bool:
    """判断文本是否像可代数校验的表达式（而非自然语言/几何证明）。

    apex-math 的解析器会把中文逐字当作符号相乘，导致 prose 被误判。此函数用于在做
    SymPy 校验前过滤掉自然语言作答，让其改走 AI 语义分析。

    Args:
        text: 待判断文本。

    Returns:
        像代数式返回 True；像自然语言散文返回 False。

    Examples:
        >>> looks_algebraic("2*x + 1"), looks_algebraic("奇函数，单调递增")
        (True, False)
    """
    text = (text or "").strip()
    if not text:
        return False
    has_math = bool(_MATH_OP.search(text))
    cjk = len(_CJK.findall(text))
    # 含 ≥2 个汉字且没有任何数学运算符 → 视为自然语言散文。
    if cjk >= 2 and not has_math:
        return False
    return has_math or bool(re.search(r"[A-Za-z]", text))


def _is_blank(user_answer: str, user_steps: list[str]) -> bool:
    return not user_answer.strip() and not any(s.strip() for s in user_steps)


def _correct_analysis() -> ErrorAnalysis:
    return ErrorAnalysis(
        error_type=SocraticErrorType.CORRECT,
        error_detail="",
        suggested_hint_level=1,
        suggested_strategy="答对了，可提升难度",
        confidence=0.95,
        is_correct=True,
    )


def _locate_step_error(user_steps: list[str], context: str) -> tuple[int, ErrorType | None]:
    """逐行校验，返回首个错误步骤的位置（1 起）与其错误类型。无错返回 (-1, None)。"""
    steps = [s for s in user_steps if s.strip()]
    if not steps:
        return -1, None
    try:
        report = check_steps(steps, context=context)
    except MathError:
        return -1, None
    for result in report.steps:
        if result.status is StepStatus.INCORRECT:
            return result.index, result.error_type
    return -1, None


def analyze_error_type(
    problem: Problem,
    user_answer: str,
    user_steps: list[str] | None = None,
    standard_solution: str = "",
    *,
    client: DeepSeekClient | None = None,
) -> ErrorAnalysis:
    """分析用户的错误类型。

    Args:
        problem: 题目。
        user_answer: 用户最终答案。
        user_steps: 用户的推导步骤（逐行）。
        standard_solution: 标准答案/解析；缺省用 ``problem.answer``。
        client: 可选 DeepSeek 客户端（用于语义级错误识别）。

    Returns:
        :class:`ErrorAnalysis`：错误类型、出错位置、细节、建议提示层级与策略、置信度。

    Examples:
        >>> from apex_deepseek import Problem
        >>> a = analyze_error_type(Problem(content="求导", answer="2x"), "2x")
        >>> a.is_correct
        True
    """
    user_answer = user_answer or ""
    steps = list(user_steps or [])
    reference = standard_solution or problem.answer or ""

    # 1) 完全空白 / 乱写 → 没思路。
    if _is_blank(user_answer, steps):
        return ErrorAnalysis(
            error_type=SocraticErrorType.NO_IDEA,
            error_detail="尚未给出任何有效作答",
            suggested_hint_level=_HINT_LEVEL_BY_TYPE[SocraticErrorType.NO_IDEA],
            suggested_strategy="从读题、梳理条件开始",
            confidence=0.9,
        )

    # 2) 正确性判定。代数式走 SymPy 等价；自然语言作答退化为字符串相等。
    if user_answer.strip() and reference.strip():
        algebraic = looks_algebraic(user_answer) and looks_algebraic(reference)
        if algebraic:
            try:
                if check_equivalence(user_answer, reference).is_equivalent:
                    return _correct_analysis()
            except MathError:
                pass  # 无法代数判定，继续走错误诊断。
        elif user_answer.strip() == reference.strip():
            return _correct_analysis()

    # 3) 逐行定位错误步骤（仅对像代数式的步骤做 SymPy 校验，避免误判散文）。
    algebraic_steps = [s for s in steps if looks_algebraic(s)]
    location, step_err = _locate_step_error(algebraic_steps, problem.content)

    # 4) 错误类型诊断（优先用步骤错误类型，否则诊断代数答案）。
    socratic_type = SocraticErrorType.UNKNOWN
    detail = ""
    confidence = 0.5
    if step_err is not None:
        socratic_type = map_math_error(step_err)
        detail = f"第 {location} 步出现{step_err.value}"
        confidence = 0.75
    elif (
        user_answer.strip()
        and reference.strip()
        and looks_algebraic(user_answer)
        and looks_algebraic(reference)
    ):
        try:
            diag = diagnose(user_answer, reference, problem_text=problem.content)
            socratic_type = map_math_error(diag.error_type)
            detail = diag.detail
            confidence = 0.7 if diag.error_type is not ErrorType.UNKNOWN else 0.4
        except MathError:
            socratic_type = SocraticErrorType.UNKNOWN

    # 5) 本地无法判定且有 client → AI 语义分析。
    if socratic_type is SocraticErrorType.UNKNOWN and client is not None:
        ai_result = _ai_classify(client, problem, user_answer, steps, reference)
        if ai_result is not None:
            socratic_type, location, detail, confidence = ai_result

    return ErrorAnalysis(
        error_type=socratic_type,
        error_location=location,
        error_detail=detail or "整体思路或结果有误",
        suggested_hint_level=_HINT_LEVEL_BY_TYPE.get(socratic_type, 2),
        suggested_strategy=_strategy_hint(socratic_type),
        confidence=round(confidence, 3),
        is_correct=False,
    )


def _strategy_hint(error_type: SocraticErrorType) -> str:
    return {
        SocraticErrorType.CALCULATION_SLIP: "指出可能算错的步骤，让学生自查",
        SocraticErrorType.FORMULA_ERROR: "引导回忆正确公式",
        SocraticErrorType.CONCEPT_CONFUSION: "用反例/类比暴露概念漏洞",
        SocraticErrorType.METHOD_IMPROPER: "引导换用更优方法",
        SocraticErrorType.NO_IDEA: "从最基础搭脚手架",
        SocraticErrorType.UNKNOWN: "逐步确认理解",
    }.get(error_type, "逐步确认理解")


_AI_CLASSIFY_PROMPT = """你是数学错误诊断专家。请判断学生作答属于哪种错误类型。

【题目】{content}
【标准答案/解析】{reference}
【学生答案】{answer}
【学生步骤】{steps}

错误类型只能从以下五选一：
单纯计算失误 / 公式记忆错误 / 核心概念混淆 / 方法选择不当 / 完全没思路

请只输出 JSON：{{"error_type": str, "error_location": int, "error_detail": str}}
其中 error_location 为出错的步骤序号（1 起，无法定位填 -1）。"""


def _ai_classify(
    client: DeepSeekClient,
    problem: Problem,
    user_answer: str,
    steps: list[str],
    reference: str,
) -> tuple[SocraticErrorType, int, str, float] | None:
    """AI 语义级错误分类。失败返回 None。"""
    prompt = _AI_CLASSIFY_PROMPT.format(
        content=problem.content,
        reference=reference or "（未提供）",
        answer=user_answer or "（空）",
        steps="；".join(steps) or "（无）",
    )
    try:
        data: dict[str, Any] = client.chat_structured(
            [ChatMessage(Role.USER, prompt)],
            required_keys=["error_type"],
            call_type="socratic",
        )
    except DeepSeekError as exc:
        _logger.warning("AI 错误分类失败：%s", exc)
        return None
    name = str(data.get("error_type", "")).strip()
    socratic_type = _VALID_TYPE_NAMES.get(name, SocraticErrorType.UNKNOWN)
    try:
        location = int(data.get("error_location", -1))
    except (TypeError, ValueError):
        location = -1
    detail = str(data.get("error_detail", "")).strip()
    return socratic_type, location, detail, 0.8
