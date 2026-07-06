"""apex-feynman 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from apex_deepseek import Problem

# 五个评分维度（中文名 → 满分均为 20）。
DIMENSIONS: tuple[str, ...] = ("准确性", "完整性", "清晰度", "简洁性", "深度理解")
DIMENSION_MAX = 20.0
TOTAL_MAX = 100.0


class FeynmanGrade(str, Enum):
    """费曼评分等级。"""

    MASTER = "费曼大师"
    GOOD = "理解良好"
    BASIC = "初步理解"
    INSUFFICIENT = "理解不足"
    NONE = "完全没懂"

    @property
    def title(self) -> str:
        """称号。"""
        return _GRADE_META[self].title

    @property
    def xp_multiplier(self) -> float:
        """XP 奖励倍率。"""
        return _GRADE_META[self].xp_multiplier

    @property
    def achievement(self) -> str:
        """解锁成就标签。"""
        return _GRADE_META[self].achievement

    @property
    def min_score(self) -> float:
        """该等级的最低分数门槛。"""
        return _GRADE_META[self].min_score


@dataclass(frozen=True, slots=True)
class _GradeMeta:
    title: str
    xp_multiplier: float
    achievement: str
    min_score: float


_GRADE_META: dict[FeynmanGrade, _GradeMeta] = {
    FeynmanGrade.MASTER: _GradeMeta("费曼大师", 3.0, "🏆 费曼大师", 90.0),
    FeynmanGrade.GOOD: _GradeMeta("小讲师", 2.0, "⭐ 优秀讲解者", 75.0),
    FeynmanGrade.BASIC: _GradeMeta("讲解新手", 1.0, "✅ 完成费曼输出", 60.0),
    FeynmanGrade.INSUFFICIENT: _GradeMeta("需要加油", 0.5, "💪 继续努力", 40.0),
    FeynmanGrade.NONE: _GradeMeta("还没理解", 0.1, "📚 回去再学学", 0.0),
}


class ProbeType(str, Enum):
    """追问类型。"""

    BOUNDARY = "边界条件追问"  # 检查是否理解适用范围
    COUNTEREXAMPLE = "反例挑战追问"  # 检查是否理解本质
    GENERALIZATION = "推广拓展追问"  # 检查是否能举一反三
    ESSENCE = "本质追问"  # 检查是否理解为什么
    DETAIL = "细节追问"  # 检查是不是死记硬背


class VivaState(str, Enum):
    """答辩会话状态。"""

    EXPLAINING = "讲解中"  # 等待用户第 1 轮讲解
    PROBING = "追问中"  # 已生成追问，等待用户回答
    COMPLETED = "已完成"  # 已综合评分

    @property
    def is_terminal(self) -> bool:
        return self is VivaState.COMPLETED


@dataclass(slots=True)
class FiveDimScore:
    """五维评分（每维 0-20，总分 0-100）。"""

    accuracy: float = 0.0  # 准确性
    completeness: float = 0.0  # 完整性
    clarity: float = 0.0  # 清晰度
    conciseness: float = 0.0  # 简洁性
    depth: float = 0.0  # 深度理解

    def __post_init__(self) -> None:
        for name in ("accuracy", "completeness", "clarity", "conciseness", "depth"):
            value = float(getattr(self, name))
            setattr(self, name, max(0.0, min(DIMENSION_MAX, round(value, 1))))

    @property
    def total(self) -> float:
        """总分（0-100）。"""
        return round(
            self.accuracy + self.completeness + self.clarity + self.conciseness + self.depth, 1
        )

    def as_mapping(self) -> dict[str, float]:
        """维度中文名 → 分数（雷达图数据）。"""
        return {
            "准确性": self.accuracy,
            "完整性": self.completeness,
            "清晰度": self.clarity,
            "简洁性": self.conciseness,
            "深度理解": self.depth,
        }

    def weakest_dimensions(self, *, limit: int = 2) -> list[str]:
        """返回得分最低的若干维度名（薄弱维度识别）。"""
        ordered = sorted(self.as_mapping().items(), key=lambda kv: kv[1])
        return [name for name, _ in ordered[:limit]]

    def to_dict(self) -> dict[str, Any]:
        data = self.as_mapping()
        data["总分"] = self.total
        return data


@dataclass(slots=True)
class ProbeQuestion:
    """一个追问。"""

    probe_type: ProbeType
    question: str
    target: str = ""  # 针对的薄弱点
    source: str = "local"  # ai / local

    def to_dict(self) -> dict[str, Any]:
        return {
            "probe_type": self.probe_type.value,
            "question": self.question,
            "target": self.target,
            "source": self.source,
        }


@dataclass(slots=True)
class FeynmanFeedback:
    """结构化反馈。"""

    score: FiveDimScore
    grade: FeynmanGrade
    strengths: list[str] = field(default_factory=list)  # ✅ 做得好的
    weaknesses: list[str] = field(default_factory=list)  # ❌ 理解有偏差
    supplements: list[str] = field(default_factory=list)  # 💡 可以补充
    suggestions: list[str] = field(default_factory=list)  # 🎯 改进建议
    xp: float = 0.0  # 本次费曼 XP
    source: str = "local"

    @property
    def total(self) -> float:
        return self.score.total


@dataclass(slots=True)
class VivaSession:
    """两轮互动答辩会话。"""

    problem: Problem
    question_id: int | None = None
    explanation: str = ""  # 第 1 轮讲解
    probes: list[ProbeQuestion] = field(default_factory=list)
    probe_answers: list[str] = field(default_factory=list)  # 第 2 轮回答
    state: VivaState = VivaState.EXPLAINING
    feedback: FeynmanFeedback | None = None


@dataclass(slots=True)
class FeynmanRecord:
    """一次费曼输出记录（用于追踪）。"""

    question_id: int | None
    total: float
    accuracy: float
    completeness: float
    clarity: float
    conciseness: float
    depth: float
    grade: str
    xp: float
    created_at: str = ""

    @classmethod
    def from_feedback(
        cls, question_id: int | None, feedback: FeynmanFeedback, *, created_at: str = ""
    ) -> "FeynmanRecord":
        s = feedback.score
        return cls(
            question_id=question_id,
            total=s.total,
            accuracy=s.accuracy,
            completeness=s.completeness,
            clarity=s.clarity,
            conciseness=s.conciseness,
            depth=s.depth,
            grade=feedback.grade.value,
            xp=feedback.xp,
            created_at=created_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "question_id": self.question_id,
            "total": self.total,
            "accuracy": self.accuracy,
            "completeness": self.completeness,
            "clarity": self.clarity,
            "conciseness": self.conciseness,
            "depth": self.depth,
            "grade": self.grade,
            "xp": self.xp,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FeynmanRecord":
        return cls(
            question_id=data.get("question_id"),
            total=float(data.get("total", 0.0)),
            accuracy=float(data.get("accuracy", 0.0)),
            completeness=float(data.get("completeness", 0.0)),
            clarity=float(data.get("clarity", 0.0)),
            conciseness=float(data.get("conciseness", 0.0)),
            depth=float(data.get("depth", 0.0)),
            grade=str(data.get("grade", "")),
            xp=float(data.get("xp", 0.0)),
            created_at=str(data.get("created_at", "")),
        )
