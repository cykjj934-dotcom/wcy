"""apex-socrates 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from apex_deepseek import CognitiveAnchor, Problem


class SocraticErrorType(str, Enum):
    """苏格拉底导师的错误类型分类（决定引导策略）。"""

    CALCULATION_SLIP = "单纯计算失误"  # 思路对，只是数字/符号算错
    FORMULA_ERROR = "公式记忆错误"  # 用错公式或记错条件
    CONCEPT_CONFUSION = "核心概念混淆"  # 基本概念理解错
    METHOD_IMPROPER = "方法选择不当"  # 方法没错但太绕/不适用
    NO_IDEA = "完全没思路"  # 空白/乱写
    CORRECT = "回答正确"  # 答对了（非错误）
    UNKNOWN = "未能判定"  # 无法本地判定

    @property
    def is_error(self) -> bool:
        return self not in (SocraticErrorType.CORRECT,)


class HintKind(str, Enum):
    """提示种类（脚手架的层级语义）。"""

    DIRECTION = "方向提示"  # Level 1
    METHOD = "方法提示"  # Level 2
    STEP = "步骤提示"  # Level 3
    KEY = "关键提示"  # Level 4
    FULL_REASONING = "完整思路"  # Level 5（不直接给答案）
    FULL_ANSWER = "完整答案"  # Level 6（给答案与详细解析）


class DialogState(str, Enum):
    """引导对话状态机的状态。"""

    AWAITING = "等待作答"  # 已读题/已给提示，等待用户提交
    CORRECT = "回答正确"  # 答对 → 表扬 → 提升难度
    GUIDING = "引导中"  # 答错 → 给提示 → 再次尝试
    REVEALED_REASONING = "已给完整思路"  # 第5次错：给完整解题思路
    REVEALED_ANSWER = "已给完整答案"  # 第6次：给答案+解析（卡壳题）
    COMPLETED = "已结束"  # 终止态

    @property
    def is_terminal(self) -> bool:
        return self in (
            DialogState.CORRECT,
            DialogState.REVEALED_ANSWER,
            DialogState.COMPLETED,
        )


@dataclass(slots=True)
class ErrorAnalysis:
    """用户作答的错误分析结果。"""

    error_type: SocraticErrorType
    error_location: int = -1  # 第几步出错（1 起；-1 表示未定位/整体）
    error_detail: str = ""  # 具体错在哪
    suggested_hint_level: int = 3  # 建议提示层级 1-6
    suggested_strategy: str = ""  # 建议引导策略
    confidence: float = 0.6  # 判定置信度 0-1
    is_correct: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_type": self.error_type.value,
            "error_location": self.error_location,
            "error_detail": self.error_detail,
            "suggested_hint_level": self.suggested_hint_level,
            "suggested_strategy": self.suggested_strategy,
            "confidence": self.confidence,
            "is_correct": self.is_correct,
        }


@dataclass(slots=True)
class ScaffoldDecision:
    """动态脚手架调控决策。"""

    hint_level: int  # 1-6
    hint_kind: HintKind
    strategy_note: str  # 调控说明
    give_full_answer: bool = False  # 是否进入兜底给答案
    difficulty_suggestion: str = "保持"  # 提升 / 保持 / 降低

    def to_dict(self) -> dict[str, Any]:
        return {
            "hint_level": self.hint_level,
            "hint_kind": self.hint_kind.value,
            "strategy_note": self.strategy_note,
            "give_full_answer": self.give_full_answer,
            "difficulty_suggestion": self.difficulty_suggestion,
        }


@dataclass(slots=True)
class Hint:
    """一条引导提示。"""

    level: int
    kind: HintKind
    content: str
    source: str = "local"  # ai / local


@dataclass(slots=True)
class DialogTurn:
    """一轮对话记录。"""

    round_index: int
    user_input: str
    state: DialogState
    error_analysis: ErrorAnalysis | None = None
    hint: Hint | None = None
    ai_text: str = ""


@dataclass(slots=True)
class TutorResponse:
    """导师对一次提交的回应。"""

    state: DialogState
    message: str  # 给用户看的引导/鼓励文本
    is_correct: bool
    finished: bool
    wrong_count: int
    hint: Hint | None = None
    error_analysis: ErrorAnalysis | None = None
    difficulty_suggestion: str = "保持"
    anchor: CognitiveAnchor | None = None


@dataclass(slots=True)
class DialogSession:
    """一道题的完整引导会话状态。"""

    problem: Problem
    question_id: int | None = None
    standard_solution: str = ""
    anchor: CognitiveAnchor = field(default_factory=CognitiveAnchor)
    turns: list[DialogTurn] = field(default_factory=list)
    wrong_count: int = 0
    correct_streak: int = 0
    state: DialogState = DialogState.AWAITING
    max_rounds: int = 5
    stuck: bool = False
    finished: bool = False

    @property
    def round_count(self) -> int:
        return len(self.turns)
