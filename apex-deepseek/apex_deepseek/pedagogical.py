"""教育学动态调控（Pedagogical Prompting）。

根据用户学习状态动态调整教学策略与提问深度，并据此生成苏格拉底引导提示词。
调控维度：用户水平、题目难度、错误类型、卡壳程度、学习状态。
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import CognitiveAnchor, Problem, UserLearningState
from .prompts.base import anchor_block, build_system_prompt
from .prompts.socratic import build_socratic_task
from .models import AgentRole


@dataclass(slots=True)
class TeachingStrategy:
    """教学策略调控结果。"""

    hint_level: int  # 1-5
    pace: str  # 节奏：slow / normal / fast
    focus: str  # 侧重：基础夯实 / 标准引导 / 拓展挑战
    tone: str  # 语气：鼓励信心 / 中性 / 提高挑战
    notes: list[str]  # 调控说明


def adjust_hint_level(user_state: UserLearningState, base_level: int = 3) -> int:
    """根据用户状态调整提示层级（1-5，越低越具体）。

    - 连续答错越多 → 层级降低（给更具体的提示）。
    - 本题尝试次数越多 → 层级降低。
    - 历史正确率高 / 连胜 → 层级提高（留更多思考空间）。

    Args:
        user_state: 用户学习状态。
        base_level: 基准层级。

    Returns:
        调整后的层级（钳制在 1-5）。

    Examples:
        >>> from apex_deepseek import UserLearningState
        >>> adjust_hint_level(UserLearningState(recent_wrong_streak=3), base_level=3)
        1
    """
    level = base_level
    # 卡壳：连续答错或本题反复尝试 → 给更具体提示（降低层级）。
    level -= min(user_state.recent_wrong_streak, 3)
    if user_state.attempts_on_current >= 2:
        level -= 1
    # 水平高 / 连胜 → 抽象一些（提高层级）。
    if user_state.accuracy >= 0.8:
        level += 1
    if user_state.recent_correct_streak >= 3:
        level += 1
    return max(1, min(5, level))


def recommend_strategy(
    user_state: UserLearningState, problem: Problem
) -> TeachingStrategy:
    """综合用户状态与题目难度，给出完整教学策略。

    Args:
        user_state: 用户学习状态。
        problem: 当前题目。

    Returns:
        :class:`TeachingStrategy`。
    """
    notes: list[str] = []

    base = 3
    # 题目难度：难题多给提示（降基准），简单题少提示（升基准）。
    if problem.difficulty >= 0.7:
        base -= 1
        notes.append("题目较难，提高提示密度。")
    elif problem.difficulty <= 0.3:
        base += 1
        notes.append("题目简单，减少提示、多留思考。")

    hint_level = adjust_hint_level(user_state, base)

    # 节奏。
    if user_state.recent_wrong_streak >= 2 or user_state.attempts_on_current >= 2:
        pace = "slow"
        notes.append("连续受挫，放慢节奏、多确认理解。")
    elif user_state.recent_correct_streak >= 3:
        pace = "fast"
        notes.append("状态良好，加快节奏。")
    else:
        pace = "normal"

    # 侧重。
    if user_state.accuracy < 0.5:
        focus = "基础夯实"
        notes.append("正确率偏低，夯实基础概念。")
    elif user_state.accuracy >= 0.8:
        focus = "拓展挑战"
        notes.append("水平较高，引导一题多解与拓展。")
    else:
        focus = "标准引导"

    # 语气。
    if user_state.recent_wrong_streak >= 2:
        tone = "鼓励信心"
    elif user_state.recent_correct_streak >= 5:
        tone = "提高挑战"
    else:
        tone = "中性"

    # 错误类型调控：概念错 → 深度引导（降层级）；计算错 → 轻提醒。
    if "概念混淆" in user_state.error_types or "概念错" in user_state.error_types:
        hint_level = max(1, hint_level - 1)
        notes.append("存在概念性错误，加强概念引导。")

    return TeachingStrategy(hint_level, pace, focus, tone, notes)


def build_socratic_prompt(
    problem: Problem,
    user_state: UserLearningState,
    cognitive_anchor: CognitiveAnchor,
    hint_level: int,
) -> str:
    """根据用户状态动态生成苏格拉底引导提示词。

    Args:
        problem: 当前题目。
        user_state: 用户学习状态。
        cognitive_anchor: 认知锚定（前序对话共识）。
        hint_level: 当前提示层级（1-5）。

    Returns:
        完整的提示词字符串（含系统角色 + 认知锚定 + 题目 + 状态 + 任务）。

    Examples:
        >>> from apex_deepseek import Problem, UserLearningState, CognitiveAnchor
        >>> p = build_socratic_prompt(Problem(content="求导"), UserLearningState(),
        ...     CognitiveAnchor(), 3)
        >>> "苏格拉底" in p
        True
    """
    system = build_system_prompt(AgentRole.SOCRATIC)
    anchor = anchor_block(cognitive_anchor.to_dict())

    problem_block = (
        "【题目信息】\n"
        f"题目：{problem.content}\n"
        f"标准答案：{problem.answer or '（暂不提供给学生）'}\n"
        f"知识点：{'、'.join(problem.knowledge_points) or '（未标注）'}"
    )
    state_block = (
        "【当前状态】\n"
        f"用户历史正确率：{user_state.accuracy * 100:.0f}%\n"
        f"本题已尝试次数：{user_state.attempts_on_current}\n"
        f"连续答错次数：{user_state.recent_wrong_streak}\n"
        f"当前提示层级：{hint_level}"
    )
    task = build_socratic_task(hint_level)

    blocks = [system]
    if anchor:
        blocks.append(anchor)
    blocks.extend([problem_block, state_block, task])
    return "\n\n".join(blocks)
