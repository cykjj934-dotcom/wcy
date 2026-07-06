"""AI 证明逻辑核查接口（Proof Checker 模式）。

本模块定义证明核查的统一入口与可注入的 AI 后端协议。能本地用 SymPy 校验的
步骤先本地校验，剩余的逻辑合理性交给注入的 AI 后端（如 apex-deepseek 的
严格教授角色）。未注入 AI 后端时退化为本地启发式核查，保证离线可用。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import ProofCheckResult, ProofStepResult, StepStatus
from .step_checker import check_steps


@runtime_checkable
class ProofLogicBackend(Protocol):
    """AI 证明核查后端协议。由 apex-deepseek 等实现。"""

    def check_proof(
        self,
        problem_context: str,
        steps: list[str],
        standard_solution: str,
        depth: str,
    ) -> dict:
        """返回 ``{is_correct, step_results, logic_gaps, suggestions, confidence}``。"""
        ...


def _normalize_steps(user_steps: list) -> list[str]:
    """把 list[Step] 或 list[str] 统一为字符串列表。"""
    out: list[str] = []
    for s in user_steps:
        if hasattr(s, "raw"):
            out.append(str(s.raw))
        else:
            out.append(str(s))
    return out


def check_proof_logic(
    problem_context: str,
    user_steps: list,
    standard_solution: str = "",
    check_depth: str = "deep",
    *,
    ai_client: ProofLogicBackend | None = None,
) -> ProofCheckResult:
    """核查推导逻辑是否完整正确。

    检查内容：逻辑跳跃、循环论证、隐含假设、构造/辅助线合理性、归纳法完整性。

    Args:
        problem_context: 题目背景。
        user_steps: 用户推导步骤（``list[str]`` 或 ``list[Step]``）。
        standard_solution: 标准答案（参考）。
        check_depth: ``shallow`` / ``deep``。
        ai_client: 可注入的 AI 后端；缺省用本地启发式核查。

    Returns:
        :class:`ProofCheckResult`。

    Raises:
        ProofCheckError: AI 后端返回格式非法。

    Examples:
        >>> r = check_proof_logic("证明等式", ["x^2-1 = (x-1)(x+1)"])
        >>> r.is_correct
        True
    """
    steps = _normalize_steps(user_steps)

    if ai_client is not None:
        return _run_ai(ai_client, problem_context, steps, standard_solution, check_depth)

    return _run_local(problem_context, steps)


def _run_ai(
    ai_client: ProofLogicBackend,
    context: str,
    steps: list[str],
    standard: str,
    depth: str,
) -> ProofCheckResult:
    from .exceptions import ProofCheckError

    try:
        raw = ai_client.check_proof(context, steps, standard, depth)
    except Exception as exc:  # noqa: BLE001
        raise ProofCheckError(f"AI 证明核查调用失败：{exc}") from exc

    if not isinstance(raw, dict) or "is_correct" not in raw:
        raise ProofCheckError(
            "AI 证明核查返回格式非法（缺少 is_correct 字段）。"
        )
    step_results = [
        ProofStepResult(
            index=int(sr.get("index", idx)),
            description=str(sr.get("description", "")),
            ok=bool(sr.get("ok", True)),
            note=str(sr.get("note", "")),
        )
        for idx, sr in enumerate(raw.get("step_results", []))
    ]
    return ProofCheckResult(
        is_correct=bool(raw["is_correct"]),
        step_results=step_results,
        logic_gaps=list(raw.get("logic_gaps", [])),
        suggestions=list(raw.get("suggestions", [])),
        confidence=float(raw.get("confidence", 0.9)),
        source="ai",
        summary=str(raw.get("summary", "")),
    )


def _run_local(context: str, steps: list[str]) -> ProofCheckResult:
    """本地启发式核查：SymPy 逐行校验 + 关键词检查归纳/反证完整性。"""
    report = check_steps(steps, context=context)
    step_results: list[ProofStepResult] = []
    logic_gaps: list[str] = []
    for r in report.steps:
        ok = r.status in (StepStatus.CORRECT, StepStatus.NEEDS_AI)
        step_results.append(ProofStepResult(r.index, r.raw, ok, r.message))
        if r.status is StepStatus.NEEDS_AI:
            logic_gaps.append(f"第 {r.index + 1} 步需进一步逻辑核查：{r.raw}")
        elif r.status is StepStatus.INCORRECT:
            logic_gaps.append(f"第 {r.index + 1} 步可能存在错误：{r.message}")

    joined = " ".join(steps)
    suggestions: list[str] = []
    if "归纳" in joined or "n=k" in joined:
        if not ("n=1" in joined or "n = 1" in joined or "基例" in joined or "当n=1" in joined):
            suggestions.append("数学归纳法应明确写出基例（如 n=1 时成立）。")
    if "假设" in joined and "矛盾" not in joined and "反证" in context:
        suggestions.append("反证法应明确指出导出的矛盾。")

    is_correct = report.incorrect_count == 0
    confidence = 0.6 if report.needs_ai else 0.8
    summary = report.summary + "（本地启发式核查，建议接入 AI 做深度逻辑核查）"
    return ProofCheckResult(
        is_correct=is_correct,
        step_results=step_results,
        logic_gaps=logic_gaps,
        suggestions=suggestions,
        confidence=confidence,
        source="local",
        summary=summary,
    )
