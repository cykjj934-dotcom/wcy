"""apex-deepseek 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Role(str, Enum):
    """对话消息角色。"""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class AgentRole(str, Enum):
    """多智能体角色（不同场景切换不同人格）。"""

    SOCRATIC = "socratic"  # 苏格拉底导师：做题引导
    PROOF_CHECKER = "proof_checker"  # 严格教授：证明核查
    VARIANT = "variant"  # 变式出题人：变式题生成
    FEYNMAN = "feynman"  # 费曼答辩官：费曼输出检验
    REVIEWER = "reviewer"  # 复盘分析师：周/月总结


class ValueTier(str, Enum):
    """调用价值分级。"""

    S = "S"  # 高价值：变式生成、深度总结、费曼点评
    A = "A"  # 中价值：苏格拉底引导、题目解析、错题分析
    B = "B"  # 低价值：简单问答、格式转换、重复确认


@dataclass(slots=True)
class ChatMessage:
    """一条对话消息。"""

    role: Role
    content: str

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role.value, "content": self.content}


@dataclass(slots=True)
class Usage:
    """token 用量。"""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens + self.reasoning_tokens

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Usage":
        data = data or {}
        details = data.get("completion_tokens_details") or {}
        return cls(
            prompt_tokens=int(data.get("prompt_tokens", 0)),
            completion_tokens=int(data.get("completion_tokens", 0)),
            reasoning_tokens=int(
                data.get("reasoning_tokens", details.get("reasoning_tokens", 0))
            ),
        )


@dataclass(slots=True)
class ChatResponse:
    """一次（非流式）对话的完整响应。"""

    content: str
    reasoning_content: str = ""  # R1 思维链
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    finish_reason: str = "stop"
    cost: float = 0.0
    cached: bool = False
    tier: ValueTier | None = None


@dataclass(slots=True)
class StreamChunk:
    """流式输出的一个增量片段。"""

    delta_content: str = ""
    delta_reasoning: str = ""
    done: bool = False
    usage: Usage | None = None


# ---------------------------------------------------------------------------
# 教育学相关模型
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class UserLearningState:
    """用户学习状态，用于动态调控教学策略。"""

    accuracy: float = 0.5  # 历史正确率 0-1
    recent_wrong_streak: int = 0  # 连续答错次数
    recent_correct_streak: int = 0  # 连续答对次数
    attempts_on_current: int = 0  # 本题已尝试次数
    error_types: list[str] = field(default_factory=list)  # 近期错误类型
    xp_rate: float = 0.0  # 单位时间 XP 获取速率
    level: int = 1


@dataclass(slots=True)
class Problem:
    """题目信息（提示词输入）。"""

    content: str
    answer: str = ""
    knowledge_points: list[str] = field(default_factory=list)
    difficulty: float = 0.5
    category: str = ""


@dataclass(slots=True)
class CognitiveAnchor:
    """认知动态锚定：压缩后的对话关键认知，每次调用注入避免 AI 失忆。"""

    misconceptions: list[str] = field(default_factory=list)  # 错误概念
    agreed_conclusions: list[str] = field(default_factory=list)  # 已达成共识
    stuck_points: list[str] = field(default_factory=list)  # 卡壳点
    current_strategy: str = ""  # 当前解题策略
    hint_level: int = 1  # 当前提示层级 1-5
    known_formulas: list[str] = field(default_factory=list)  # 已知公式
    attempted_methods: list[str] = field(default_factory=list)  # 已尝试方法

    def to_dict(self) -> dict[str, Any]:
        return {
            "misconceptions": self.misconceptions,
            "agreed_conclusions": self.agreed_conclusions,
            "stuck_points": self.stuck_points,
            "current_strategy": self.current_strategy,
            "hint_level": self.hint_level,
            "known_formulas": self.known_formulas,
            "attempted_methods": self.attempted_methods,
        }
