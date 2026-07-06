"""apex-math 数据模型与枚举。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ProblemType(str, Enum):
    """题型分类。决定使用何种校验策略。"""

    ALGEBRA_SIMPLIFY = "代数化简"
    SOLVE_EQUATION = "解方程"
    CALCULUS = "微积分"  # 求导/积分/极限
    SEQUENCE = "数列"
    TRIGONOMETRY = "三角恒等变换"
    INEQUALITY_PROOF = "不等式证明"
    ANALYTIC_GEOMETRY = "解析几何计算"
    GEOMETRY_PROOF = "几何证明"
    CONSTRUCTION = "构造法"
    INDUCTION = "数学归纳法"
    WORD_PROBLEM = "应用题"
    UNKNOWN = "未知"


class VerificationStrategy(str, Enum):
    """校验策略。"""

    SYMPY_ONLY = "纯SymPy"
    SYMPY_AND_AI = "SymPy+AI"
    AI_ONLY = "纯AI逻辑核查"


class StepStatus(str, Enum):
    """逐行校验中单步状态。"""

    CORRECT = "correct"  # ✅ SymPy 校验通过
    INCORRECT = "incorrect"  # ❌ SymPy 校验失败
    NEEDS_AI = "needs_ai"  # ⚠️ SymPy 无法校验，需 AI 逻辑核查
    UNPARSEABLE = "unparseable"  # 无法解析为可校验形式


class ErrorType(str, Enum):
    """错误类型分类。"""

    CALCULATION = "计算错误"
    FORMULA = "公式记错"
    CONCEPT = "概念混淆"
    LOGIC_GAP = "逻辑跳跃"
    CIRCULAR = "循环论证"
    HIDDEN_ASSUMPTION = "隐含假设"
    DOMAIN = "定义域错误"
    METHOD_CHOICE = "方法选择不当"
    NONE = "无错误"
    UNKNOWN = "未知错误"


@dataclass(slots=True)
class EquivalenceResult:
    """多维同构校验结果。"""

    is_equivalent: bool
    confidence: float  # 0-1
    method: str
    details: dict[str, Any] = field(default_factory=dict)
    counter_example: tuple[Any, ...] | None = None

    def __bool__(self) -> bool:
        return self.is_equivalent


@dataclass(slots=True)
class Step:
    """用户提交的一步推导。"""

    index: int
    raw: str  # 原始文本/LaTeX
    lhs: str | None = None  # 等式左侧（若可拆分）
    rhs: str | None = None  # 等式右侧


@dataclass(slots=True)
class StepResult:
    """单步校验结果。"""

    index: int
    raw: str
    status: StepStatus
    message: str = ""
    error_type: ErrorType | None = None


@dataclass(slots=True)
class StepCheckReport:
    """逐行校验报告。"""

    steps: list[StepResult]
    all_correct: bool
    needs_ai: bool  # 是否存在需 AI 核查的步骤
    summary: str = ""

    @property
    def correct_count(self) -> int:
        return sum(1 for s in self.steps if s.status is StepStatus.CORRECT)

    @property
    def incorrect_count(self) -> int:
        return sum(1 for s in self.steps if s.status is StepStatus.INCORRECT)


@dataclass(slots=True)
class ProofStepResult:
    """证明逐步核查结果（AI）。"""

    index: int
    description: str
    ok: bool
    note: str = ""


@dataclass(slots=True)
class ProofCheckResult:
    """AI 证明逻辑核查结果。"""

    is_correct: bool
    step_results: list[ProofStepResult] = field(default_factory=list)
    logic_gaps: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    confidence: float = 0.0
    source: str = "local"  # local / ai
    summary: str = ""


@dataclass(slots=True)
class ClassificationResult:
    """题型分类结果。"""

    problem_type: ProblemType
    strategy: VerificationStrategy
    confidence: float
    matched_keywords: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ErrorDiagnosis:
    """错误诊断结果。"""

    has_error: bool
    error_type: ErrorType
    detail: str
    correct_answer: str | None = None
    knowledge_point: str | None = None
    suggestions: list[str] = field(default_factory=list)
