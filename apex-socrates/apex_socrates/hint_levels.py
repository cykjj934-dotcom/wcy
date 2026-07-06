"""提示层级定义与卡壳兜底阶梯。

5 级渐进提示 + 兜底答案，确保「不直接给答案」但也「不死循环」：

- Level 1 方向提示：指出从哪入手
- Level 2 方法提示：点出可用的方法
- Level 3 步骤提示：给出关键的第一步
- Level 4 关键提示：点破核心难点
- Level 5 完整思路：给完整解题思路（仍不直接给答案）
- Level 6 完整答案：给答案与详细解析（标记为卡壳题）
"""

from __future__ import annotations

from dataclasses import dataclass

from apex_deepseek import ChatMessage, CognitiveAnchor, DeepSeekClient, Problem, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger

from .models import ErrorAnalysis, Hint, HintKind, SocraticErrorType

_logger = get_logger("apex.socrates")

MIN_LEVEL = 1
MAX_LEVEL = 6


@dataclass(slots=True)
class HintSpec:
    """某一层级的提示规格。"""

    level: int
    kind: HintKind
    name: str
    description: str
    depth: str  # abstract（抽象，留思考空间）/ concrete（具体，多支撑）


HINT_SPECS: dict[int, HintSpec] = {
    1: HintSpec(1, HintKind.DIRECTION, "方向提示", "指出从题目的哪个条件/目标入手", "abstract"),
    2: HintSpec(2, HintKind.METHOD, "方法提示", "点出可以使用的方法或工具", "abstract"),
    3: HintSpec(3, HintKind.STEP, "步骤提示", "给出关键的第一步该怎么做", "concrete"),
    4: HintSpec(4, HintKind.KEY, "关键提示", "点破本题的核心难点/陷阱", "concrete"),
    5: HintSpec(5, HintKind.FULL_REASONING, "完整思路", "给出完整解题思路（不直接给答案）", "concrete"),
    6: HintSpec(6, HintKind.FULL_ANSWER, "完整答案", "给出完整答案与详细解析", "concrete"),
}

# 错误类型 → 引导基调（用于本地模板措辞）。
_TONE_BY_ERROR: dict[SocraticErrorType, str] = {
    SocraticErrorType.CALCULATION_SLIP: "思路是对的，重点检查运算细节。",
    SocraticErrorType.FORMULA_ERROR: "方向没错，关键是用对公式。",
    SocraticErrorType.CONCEPT_CONFUSION: "我们先把概念理清楚。",
    SocraticErrorType.METHOD_IMPROPER: "方法可以更巧妙一些。",
    SocraticErrorType.NO_IDEA: "别急，我们从最基础的开始。",
    SocraticErrorType.UNKNOWN: "我们一步步来。",
    SocraticErrorType.CORRECT: "",
}


def clamp_level(level: int) -> int:
    """把层级钳制到 [MIN_LEVEL, MAX_LEVEL]。"""
    return max(MIN_LEVEL, min(MAX_LEVEL, level))


def level_to_kind(level: int) -> HintKind:
    """层级 → 提示种类。"""
    return HINT_SPECS[clamp_level(level)].kind


def ladder_level(wrong_count: int) -> int:
    """卡壳兜底阶梯：第 N 次错对应第 N 级提示（封顶 6）。

    Args:
        wrong_count: 累计答错次数（≥1）。

    Returns:
        提示层级 1-6。

    Examples:
        >>> ladder_level(1), ladder_level(5), ladder_level(9)
        (1, 5, 6)
    """
    return clamp_level(max(1, wrong_count))


def _local_hint_text(
    spec: HintSpec,
    problem: Problem,
    analysis: ErrorAnalysis,
    standard_solution: str,
) -> str:
    """无 AI 时的本地提示模板（按层级与错误类型生成引导语，不直接给答案）。"""
    tone = _TONE_BY_ERROR.get(analysis.error_type, "我们一步步来。")
    kps = "、".join(problem.knowledge_points) or "本题考点"
    detail = analysis.error_detail or "再核对一下关键步骤"

    if spec.level == 1:
        return f"{tone}先看看题目给了哪些条件，要求的是什么？想想这和「{kps}」有什么关系。"
    if spec.level == 2:
        return f"{tone}回忆一下处理「{kps}」常用的方法，哪一个最贴合这道题？"
    if spec.level == 3:
        return f"{tone}试着写出关键的第一步——把已知条件按「{kps}」的定义/公式落到纸面上。"
    if spec.level == 4:
        return f"{tone}本题的核心难点在于：{detail}。抓住这一点再推一次。"
    if spec.level == 5:
        return (
            f"{tone}完整思路：①明确目标与条件；②围绕「{kps}」选定方法；"
            f"③逐步推导并留意：{detail}；④回代检验。按这个思路自己写出答案。"
        )
    # Level 6：给完整答案与解析。
    answer = problem.answer or standard_solution or "（参考标准解析）"
    return (
        f"这道题先放一放，我们一起把它彻底搞懂。\n"
        f"参考答案：{answer}\n"
        f"解析要点：围绕「{kps}」，注意{detail}。这道题已加入错题本，过几天再来挑战。"
    )


def build_hint(
    level: int,
    problem: Problem,
    analysis: ErrorAnalysis,
    anchor: CognitiveAnchor,
    *,
    client: DeepSeekClient | None = None,
    standard_solution: str = "",
) -> Hint:
    """构造一条提示（AI 优先，失败/无 client 时本地模板兜底）。

    Args:
        level: 提示层级 1-6。
        problem: 题目。
        analysis: 错误分析。
        anchor: 认知锚定（注入 AI 以保持前后一致）。
        client: 可选 DeepSeek 客户端。
        standard_solution: 标准解析（Level 6 使用）。

    Returns:
        :class:`Hint`。
    """
    spec = HINT_SPECS[clamp_level(level)]
    if client is not None:
        try:
            text = _ai_hint_text(client, spec, problem, analysis, anchor, standard_solution)
            return Hint(level=spec.level, kind=spec.kind, content=text, source="ai")
        except DeepSeekError as exc:
            _logger.warning("AI 生成提示失败，使用本地模板：%s", exc)
    text = _local_hint_text(spec, problem, analysis, standard_solution)
    return Hint(level=spec.level, kind=spec.kind, content=text, source="local")


_AI_HINT_PROMPT = """你是苏格拉底式数学引导导师。**绝不直接给出答案**（Level 6 除外），
而是通过提问引导学生自己想出来。

【题目】{content}
【知识点】{kps}
【学生错误类型】{error_type}
【错在哪】{detail}
【前序共识（认知锚定）】{anchor}

【本轮任务】给出「{kind}（Level {level}）」级别的引导：{desc}。
要求：{constraint}
请直接输出引导语（1-3 句，口语化、鼓励性），不要解释你在做什么。"""


def _ai_hint_text(
    client: DeepSeekClient,
    spec: HintSpec,
    problem: Problem,
    analysis: ErrorAnalysis,
    anchor: CognitiveAnchor,
    standard_solution: str,
) -> str:
    if spec.level >= 6:
        constraint = "这是兜底环节，请给出完整答案与简明解析，并鼓励学生加入错题本复习。"
    elif spec.level == 5:
        constraint = "给出完整解题思路，但**不要写出最终答案**，让学生自己算出来。"
    else:
        constraint = "只点拨不解题，给学生留出思考空间，绝不写出答案。"

    anchor_summary = "；".join(
        anchor.agreed_conclusions + anchor.misconceptions
    ) or "（无）"
    prompt = _AI_HINT_PROMPT.format(
        content=problem.content,
        kps="、".join(problem.knowledge_points) or "（未标注）",
        error_type=analysis.error_type.value,
        detail=analysis.error_detail or "（未定位）",
        anchor=anchor_summary,
        kind=spec.kind.value,
        level=spec.level,
        desc=spec.description,
        constraint=constraint,
    )
    resp = client.chat([ChatMessage(Role.USER, prompt)], call_type="socratic", use_cache=False)
    return resp.content.strip()
