"""apex-math — Project Apex 高容错数学判定引擎。

基于 SymPy 的本地精准校验 + 可注入 AI 逻辑核查双轨：能本地算的绝不调 AI，
AI 只做逻辑判断。提供表达式解析、多维同构校验、逐行推导校验、题型分类与
错误诊断。

典型用法::

    from apex_math import check_equivalence, classify
    r = check_equivalence("sin(x)**2 + cos(x)**2", "1")   # r.is_equivalent -> True
"""

from __future__ import annotations

from . import algebra, calculus, trigonometry
from .classifier import can_verify_locally, classify, needs_ai, strategy_for
from .equivalence import are_equivalent, check_equivalence
from .error_diagnosis import diagnose
from .exceptions import (
    CalculationError,
    EquivalenceError,
    MathError,
    ParseError,
    ProofCheckError,
)
from .models import (
    ClassificationResult,
    EquivalenceResult,
    ErrorDiagnosis,
    ErrorType,
    ProblemType,
    ProofCheckResult,
    ProofStepResult,
    Step,
    StepCheckReport,
    StepResult,
    StepStatus,
    VerificationStrategy,
)
from .parser import parse_equation, parse_expression, split_relation
from .proof_checker import ProofLogicBackend, check_proof_logic
from .step_checker import check_steps

__all__ = [
    "CalculationError",
    "ClassificationResult",
    "EquivalenceError",
    "EquivalenceResult",
    "ErrorDiagnosis",
    "ErrorType",
    "MathError",
    "ParseError",
    "ProblemType",
    "ProofCheckError",
    "ProofCheckResult",
    "ProofLogicBackend",
    "ProofStepResult",
    "Step",
    "StepCheckReport",
    "StepResult",
    "StepStatus",
    "VerificationStrategy",
    "algebra",
    "are_equivalent",
    "calculus",
    "can_verify_locally",
    "check_equivalence",
    "check_proof_logic",
    "check_steps",
    "classify",
    "diagnose",
    "needs_ai",
    "parse_equation",
    "parse_expression",
    "split_relation",
    "strategy_for",
    "trigonometry",
]

__version__ = "0.1.0"
