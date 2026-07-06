"""AI 深度解析（带本地兜底）。"""

from __future__ import annotations

from typing import Any

from apex_deepseek import DeepSeekClient
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .exceptions import AIParseError
from .local_parser import parse_question_local, parse_solution_local
from .models import (
    KnowledgeDict,
    ParseSource,
    QuestionDict,
    QuestionType,
    StepDict,
)
from .prompts import question_parse_prompt, solution_parse_prompt
from .validator import validate_question

_logger = get_logger("apex.parser")

_TYPE_MAP = {
    "选择题": QuestionType.CHOICE,
    "填空题": QuestionType.FILL,
    "解答题": QuestionType.SOLVE,
    "证明题": QuestionType.PROOF,
}


def parse_question(
    raw_text: str,
    client: DeepSeekClient | None = None,
    *,
    allow_local_fallback: bool = True,
    verify: bool = True,
) -> QuestionDict:
    """把原始题目文本解析为结构化数据。

    优先调用 DeepSeek 深度解析；失败（API 错误/预算/结构非法）时若允许则
    退化为本地兜底解析（标记待人工确认）。

    Args:
        raw_text: 原始题目文本。
        client: DeepSeek 客户端；为 None 时直接走本地解析。
        allow_local_fallback: AI 失败时是否回退本地解析。
        verify: 是否用 apex-math 对结果做校验与置信度评估。

    Returns:
        :class:`QuestionDict`。

    Raises:
        AIParseError: AI 解析失败且不允许本地兜底。
    """
    if not raw_text or not raw_text.strip():
        raise AIParseError("题目文本为空。修复建议：传入非空文本。")

    if client is None:
        q = parse_question_local(raw_text)
        return validate_question(q) if verify else q

    try:
        data = client.chat_structured(
            _user_msg(question_parse_prompt(raw_text)),
            required_keys=["content"],
            call_type="question_parse",
        )
        q = _question_from_ai(data)
    except DeepSeekError as exc:
        if not allow_local_fallback:
            raise AIParseError(f"AI 解析失败：{exc}") from exc
        _logger.warning("AI 解析失败，回退本地解析：%s", exc)
        q = parse_question_local(raw_text)

    return validate_question(q) if verify else q


def parse_solution(
    solution_text: str,
    *,
    problem: str = "",
    client: DeepSeekClient | None = None,
    verify: bool = True,
) -> list[StepDict]:
    """把解答过程拆分为步骤，并（可选）逐步做本地数学校验。

    Args:
        solution_text: 解答文本。
        problem: 题目背景（供 AI 参考）。
        client: DeepSeek 客户端；为 None 时本地拆分。
        verify: 是否用 apex-math 校验每步。

    Returns:
        步骤列表。
    """
    if client is None:
        steps = parse_solution_local(solution_text)
    else:
        try:
            data = client.chat_structured(
                _user_msg(solution_parse_prompt(problem, solution_text)),
                call_type="solution_parse",
                validator=lambda o: isinstance(o, list),
            )
            steps = [_step_from_ai(i, s) for i, s in enumerate(data)]
        except DeepSeekError as exc:
            _logger.warning("AI 解答解析失败，回退本地：%s", exc)
            steps = parse_solution_local(solution_text)

    if verify and steps:
        _verify_steps(steps, problem)
    return steps


def _verify_steps(steps: list[StepDict], problem: str) -> None:
    """用 apex-math 逐行校验，写回 verified 标记。"""
    from apex_math import StepStatus, check_steps

    report = check_steps([s.content for s in steps], context=problem)
    for step, result in zip(steps, report.steps):
        if result.status is StepStatus.CORRECT:
            step.verified = True
        elif result.status is StepStatus.INCORRECT:
            step.verified = False
        else:
            step.verified = None  # 需 AI 核查


def _question_from_ai(data: dict[str, Any]) -> QuestionDict:
    kps = [
        KnowledgeDict(
            name=str(k.get("name", "")),
            importance=float(k.get("importance", 0.5)),
            role=str(k.get("role", "核心考点")),
        )
        for k in data.get("knowledge_points", [])
        if isinstance(k, dict) and k.get("name")
    ]
    return QuestionDict(
        content=str(data.get("content", "")),
        conditions=[str(c) for c in data.get("conditions", [])],
        goal=str(data.get("goal", "")),
        answer=str(data.get("answer", "")),
        category=str(data.get("category", "")),
        sub_category=str(data.get("sub_category", "")),
        difficulty=float(data.get("difficulty", 0.5)),
        question_type=_TYPE_MAP.get(str(data.get("question_type", "")), QuestionType.UNKNOWN),
        knowledge_points=kps,
        source=ParseSource.AI,
    )


def _step_from_ai(index: int, data: dict[str, Any]) -> StepDict:
    return StepDict(
        index=int(data.get("index", index)),
        content=str(data.get("content", "")),
        is_key=bool(data.get("is_key", False)),
        method=str(data.get("method", "")),
    )


def _user_msg(prompt: str) -> list:
    from apex_deepseek import ChatMessage, Role

    return [ChatMessage(Role.USER, prompt)]
