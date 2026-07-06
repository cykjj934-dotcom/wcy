"""apex-mistakes 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MistakeType(str, Enum):
    """错误类型（扩展至 12 类，覆盖更细粒度）。"""

    CONCEPT = "概念错误"  # 知识点没懂
    CALCULATION = "计算错误"  # 粗心算错
    METHOD = "思路错误"  # 方法不对
    MISREAD = "审题错误"  # 看错题目
    TRAP = "陷阱错误"  # 掉入出题陷阱
    FORMULA = "公式错误"  # 用错/记错公式
    DOMAIN = "定义域错误"  # 忽略定义域/值域
    CASE = "分类讨论遗漏"  # 未全面讨论
    TIME_PRESSURE = "时间压力"  # 考试紧张导致失误
    LACK_PRACTICE = "练习不足"  # 熟练度不够
    LOGIC = "逻辑推理错误"  # 推理链条断裂
    NOTATION = "符号/书写错误"  # 符号用错或书写不规范
    UNKNOWN = "未知"

    @classmethod
    def from_db(cls, value: str | None) -> "MistakeType":
        """把数据库 attempts.mistake_type 字符串映射为枚举。"""
        mapping = {
            "概念错": cls.CONCEPT, "概念错误": cls.CONCEPT,
            "计算错": cls.CALCULATION, "计算错误": cls.CALCULATION, "粗心": cls.CALCULATION,
            "粗心错": cls.CALCULATION,
            "思路错": cls.METHOD, "思路错误": cls.METHOD, "方法错": cls.METHOD, "方法错误": cls.METHOD,
            "审题错": cls.MISREAD, "审题错误": cls.MISREAD,
            "陷阱": cls.TRAP, "陷阱错误": cls.TRAP,
            "公式错": cls.FORMULA, "公式错误": cls.FORMULA, "记错公式": cls.FORMULA,
            "定义域": cls.DOMAIN, "定义域错误": cls.DOMAIN,
            "分类讨论": cls.CASE, "分类遗漏": cls.CASE,
            "时间": cls.TIME_PRESSURE, "紧张": cls.TIME_PRESSURE,
            "练习不足": cls.LACK_PRACTICE, "不熟练": cls.LACK_PRACTICE,
            "逻辑": cls.LOGIC, "推理错误": cls.LOGIC,
            "符号": cls.NOTATION, "书写": cls.NOTATION,
            "概念性错误": cls.CONCEPT,
        }
        return mapping.get((value or "").strip(), cls.UNKNOWN)


class Severity(str, Enum):
    """错题严重程度。"""

    NORMAL = "普通"
    IMPORTANT = "重要"
    SEVERE = "严重"


class MasteryLevel(str, Enum):
    """错题掌握程度（按连续正确次数）。"""

    NOT_MASTERED = "未掌握"  # 连续正确 0 次（红）
    INITIAL = "初步掌握"  # 1-2 次（橙）
    BASIC = "基本掌握"  # 3-4 次（黄）
    FULL = "完全掌握"  # 5+ 次（绿）

    @property
    def color(self) -> str:
        return {"未掌握": "red", "初步掌握": "orange",
                "基本掌握": "yellow", "完全掌握": "green"}[self.value]


@dataclass(slots=True)
class MistakeEntry:
    """一道错题的归集记录。"""

    question_id: int
    wrong_count: int
    consecutive_correct: int
    last_wrong_at: str | None
    mastery: MasteryLevel
    severity: Severity
    error_types: list[MistakeType] = field(default_factory=list)
    note: str = ""
    is_high_frequency: bool = False  # 高频错题

    @property
    def is_mastered(self) -> bool:
        return self.mastery is MasteryLevel.FULL


@dataclass(slots=True)
class WeakPoint:
    """薄弱知识点。"""

    knowledge_id: int
    name: str
    mistake_count: int
    accuracy: float  # 0-1
    suggestion: str


@dataclass(slots=True)
class MistakeStats:
    """错题统计。"""

    total: int
    by_category: dict[str, int]
    by_error_type: dict[str, int]
    high_frequency: list[int]  # 高频错题 id TOP
    week_added: int
    month_added: int
    mastered_count: int

    @property
    def mastery_rate(self) -> float:
        return round(self.mastered_count / self.total, 4) if self.total else 0.0
