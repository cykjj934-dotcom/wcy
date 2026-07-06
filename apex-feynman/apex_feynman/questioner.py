"""追问生成器。

针对用户讲解中的薄弱点生成 1-3 个有深度的追问（边界条件/反例挑战/推广拓展/本质/
细节）。AI 优先，失败或无 client 时用本地模板兜底（按讲解缺口选择追问类型）。
"""

from __future__ import annotations

from collections.abc import Callable

from apex_deepseek import ChatMessage, DeepSeekClient, Problem, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import ProbeQuestion, ProbeType
from .scoring import _DEPTH_MARKERS

_logger = get_logger("apex.feynman")

_BOUNDARY_WORDS = ["范围", "条件", "前提", "定义域", "当", "如果", "区间"]
_GENERAL_WORDS = ["一般", "推广", "任意", "所有", "通用"]

# 各类型的本地追问模板（按知识点参数化）。
_TEMPLATES: dict[ProbeType, Callable[[str], str]] = {
    ProbeType.BOUNDARY: lambda kp: f"你讲的这个方法，在「{kp}」的边界情形（如参数取 0 或区间端点）还成立吗？为什么？",
    ProbeType.COUNTEREXAMPLE: lambda kp: f"如果按你的逻辑，能不能举一个「{kp}」的反例？如果举不出来，说明你的结论的适用条件是什么？",
    ProbeType.GENERALIZATION: lambda kp: f"这个结论能不能推广到更一般的「{kp}」情形？需要补充什么条件？",
    ProbeType.ESSENCE: lambda kp: f"「{kp}」这一步的本质是什么？为什么这样做就可以？背后的原理是什么？",
    ProbeType.DETAIL: lambda kp: f"你提到的「{kp}」中的关键一步是怎么来的？能再具体推导一下吗？",
}


def _select_probe_types(explanation: str) -> list[ProbeType]:
    """根据讲解缺口选择追问类型（缺什么补什么）。"""
    text = explanation or ""
    selected: list[ProbeType] = []
    # 缺深度 → 本质追问。
    if not any(m in text for m in _DEPTH_MARKERS):
        selected.append(ProbeType.ESSENCE)
    # 缺边界/条件 → 边界条件追问。
    if not any(w in text for w in _BOUNDARY_WORDS):
        selected.append(ProbeType.BOUNDARY)
    # 缺推广视角 → 推广拓展。
    if not any(w in text for w in _GENERAL_WORDS):
        selected.append(ProbeType.GENERALIZATION)
    # 补充细节与反例，保证多样性。
    for ptype in (ProbeType.DETAIL, ProbeType.COUNTEREXAMPLE, ProbeType.ESSENCE):
        if ptype not in selected:
            selected.append(ptype)
    return selected


def local_probes(
    problem: Problem, explanation: str, *, max_probes: int = 3
) -> list[ProbeQuestion]:
    """本地模板生成追问。

    Args:
        problem: 题目。
        explanation: 用户讲解。
        max_probes: 最多追问数。

    Returns:
        追问列表（1..max_probes 个）。
    """
    kp = (problem.knowledge_points[0] if problem.knowledge_points else "") or (
        problem.category or "本题"
    )
    types = _select_probe_types(explanation)[: max(1, max_probes)]
    return [
        ProbeQuestion(
            probe_type=ptype,
            question=_TEMPLATES[ptype](kp),
            target=f"检验对「{kp}」的{ptype.value}",
            source="local",
        )
        for ptype in types
    ]


_PROBE_PROMPT = """你是费曼答辩官，针对学生的讲解发起追问，检验其是否真正理解。

【题目】{content}
【学生讲解】{explanation}

请找出讲解中的模糊点/逻辑漏洞，生成 {n} 个**有深度**的追问。追问类型从以下选择：
边界条件追问 / 反例挑战追问 / 推广拓展追问 / 本质追问 / 细节追问

请只输出 JSON 数组：
[{{"probe_type": str, "question": str, "target": str}}]"""

_TYPE_BY_NAME = {t.value: t for t in ProbeType}


def generate_probes(
    problem: Problem,
    explanation: str,
    *,
    max_probes: int = 3,
    client: DeepSeekClient | None = None,
) -> list[ProbeQuestion]:
    """生成针对薄弱点的追问（AI 优先，本地兜底）。

    Args:
        problem: 题目。
        explanation: 第 1 轮讲解。
        max_probes: 最多追问数（1-3）。
        client: 可选 DeepSeek 客户端。

    Returns:
        追问列表（至少 1 个）。
    """
    max_probes = max(1, min(3, max_probes))
    if client is not None:
        try:
            probes = _ai_probes(client, problem, explanation, max_probes)
            if probes:
                return probes[:max_probes]
        except DeepSeekError as exc:
            _logger.warning("AI 生成追问失败，回退本地模板：%s", exc)
    return local_probes(problem, explanation, max_probes=max_probes)


def _ai_probes(
    client: DeepSeekClient, problem: Problem, explanation: str, n: int
) -> list[ProbeQuestion]:
    data = client.chat_structured(
        [ChatMessage(Role.USER, _PROBE_PROMPT.format(
            content=problem.content, explanation=explanation or "（空）", n=n))],
        call_type="feynman_review",
        validator=lambda obj: isinstance(obj, list),
    )
    out: list[ProbeQuestion] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question", "")).strip()
        if not question:
            continue
        ptype = _TYPE_BY_NAME.get(str(item.get("probe_type", "")).strip(), ProbeType.ESSENCE)
        out.append(
            ProbeQuestion(
                probe_type=ptype,
                question=question,
                target=str(item.get("target", "")).strip(),
                source="ai",
            )
        )
    return out
