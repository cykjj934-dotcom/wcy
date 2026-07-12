"""统一判分接口 — CPU 优先，AI 仅在必要时介入。

设计原则：
- 选择题 / 填空题：100% SymPy，<50ms，零 AI 成本
- 步骤校验：SymPy + 数值采样，<100ms
- 解答题：AI 按步骤评分（唯一需要 AI 的场景）

本模块对现有 check_answer() / step_check_equivalence() 等逻辑进行提炼封装，
提供统一的 GradeResult 数据类和 Grader 工具类。
存量调用方（practice.py 等）保持不变，可选择性逐步迁移至 Grader 接口。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# ══════════════════════════════════════════════════════════════════════════════
# 数据模型
# ══════════════════════════════════════════════════════════════════════════════


@dataclass
class GradeResult:
    """判分结果。

    属性：
    - is_correct: bool | None  — None 表示无法判定（需 AI 介入）
    - confidence: float         — 置信度 0.0 ~ 1.0
    - method: str              — "sympy" | "rule" | "ai" | "numeric" | "text"
    - message: str | None      — 人类可读反馈
    - score: int | None        — 解答题 0-100 分，其他题型 None
    - error_type: str | None   — 错误类型（概念错误 / 公式错误 / 计算错误 等）
    - detail: str | None        — 补充说明（如参考答案）
    - needs_ai: bool = False   — True 表示需要 AI 才能完成判分
    """

    is_correct: bool | None
    confidence: float
    method: str
    message: str | None = None
    score: int | None = None
    error_type: str | None = None
    detail: str | None = None
    needs_ai: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "correct": self.is_correct,
            "confidence": self.confidence,
            "method": self.method,
            "message": self.message,
            "score": self.score,
            "error_type": self.error_type,
            "detail": self.detail,
        }


# ══════════════════════════════════════════════════════════════════════════════
# LaTeX / SymPy 辅助
# ══════════════════════════════════════════════════════════════════════════════

_STRIP_RE = re.compile(r"[\s$\\]")
_FULLWIDTH = str.maketrans("\uff08\uff09\uff0c\uff1b\uff1a\uff5b\uff5d", "(),;:{}")
_LATEX_RE = re.compile(r"\$[^$]+\$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_MATH_OP_RE = re.compile(r"[0-9=+\-*/^()<>]")
_INF_MAP = (("\\infty", "\u221e"), ("+\u221e", "\u221e"), ("inf", "\u221e"), ("oo", "\u221e"))
_BOUNDARY_CHARS = "\uff0c\u3002\uff1b\uff0e\uff08\n"
_CHOICE_TYPES = {"single_choice", "multi_choice"}
_CHOICE_LETTER_RE = re.compile(r"[A-Z]")
_ERROR_TYPES = {"概念错误", "公式错误", "计算错误", "审题错误", "步骤缺失", "方法错误"}


def _normalize_formula(text: str) -> str:
    try:
        from apex_math_formula import normalize_latex
        return normalize_latex(text or "")
    except Exception:  # noqa: BLE001
        return text or ""


def _strip_math(text: str) -> str:
    return _normalize_formula((text or "").replace("$", "").strip())


def _normalize_text(text: str) -> str:
    normalized = _normalize_formula(text or "")
    return _STRIP_RE.sub("", normalized.translate(_FULLWIDTH)).lower()


def _norm_compare(text: str) -> str:
    s = _normalize_formula(text or "").strip().translate(_FULLWIDTH)
    for a, b in _INF_MAP:
        s = s.replace(a, b)
    return _STRIP_RE.sub("", s).lower()


def _looks_algebraic(text: str) -> bool:
    text = (text or "").strip()
    if not text:
        return False
    has_math = bool(_MATH_OP_RE.search(text))
    if len(_CJK_RE.findall(text)) >= 2 and not has_math:
        return False
    return has_math or bool(re.search(r"[A-Za-z]", text))


def _judgeable_algebraic(text: str) -> bool:
    return ("{" not in text and "}" not in text
            and not _CJK_RE.search(text or "") and _looks_algebraic(text))


def _extract_core_answer(standard: str) -> str:
    """从包含解释文字的 answer 中取出纯数学答案。"""
    s = (standard or "").strip()
    m = _LATEX_RE.search(s)
    if m:
        delim_positions = [s.find(d) for d in _BOUNDARY_CHARS if s.find(d) > 0]
        delim_pos = min(delim_positions) if delim_positions else 100000
        if m.start() < delim_pos:
            return m.group()[1:-1].strip()
        if delim_pos < 100000:
            return s[:delim_pos].strip()
        return m.group()[1:-1].strip()
    for delim in _BOUNDARY_CHARS:
        idx = s.find(delim)
        if idx > 0:
            return s[:idx].strip()
    return s


def _as_set(text: str) -> frozenset | None:
    s = _normalize_formula(text or "").strip().replace("\\{", "{").replace("\\}", "}").replace("\\,", ",").replace(" ", "")
    if not (s.startswith("{") and s.endswith("}")):
        return None
    inner = s[1:-1]
    if not inner:
        return frozenset()
    elems = set()
    for raw in inner.split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            from apex_math import parse_expression
            elems.add(str(parse_expression(raw)))
        except Exception:  # noqa: BLE001
            elems.add(_normalize_text(raw))
    return frozenset(elems)


def _choice_letters(text: str) -> str:
    return "".join(sorted(set(_CHOICE_LETTER_RE.findall((text or "").upper()))))


# ══════════════════════════════════════════════════════════════════════════════
# Grader 统一判分器
# ══════════════════════════════════════════════════════════════════════════════


class Grader:
    """统一判分器。

    使用示例::

        grader = Grader()
        result = grader.check_equivalence("x^2+1", "1+x^2")
        # GradeResult(is_correct=True, confidence=0.97, method="sympy", ...)

        result = grader.judge_answer(
            question_type="solution",
            student_answer="$x=2$",
            correct_answer="$x=2$",
        )
        # GradeResult(is_correct=None, confidence=0.0, method="ai", needs_ai=True, ...)
    """

    # 允许相似度判定的答案类型（纯中文，无数学符号）
    _TEXTUAL_RE = re.compile(r"[0-9=+\-*/^()<>√∞√∈∪∩\[\]a-zA-Z]")

    def check_equivalence(self, student_expr: str, correct_expr: str) -> GradeResult:
        """SymPy 精确等价判定（填空题核心）。

        策略：
        1. 规范化后精确字符串匹配
        2. apex-math are_equivalent 代数等价判定
        3. 数值采样回退
        4. 无法判定 → needs_ai=True
        """
        student = (student_expr or "").strip()
        correct = (correct_expr or "").strip()

        # 0. 空答案
        if not student:
            return GradeResult(
                is_correct=False, confidence=1.0, method="rule",
                message="未作答", error_type="步骤缺失",
            )

        # 1. 规范化精确匹配
        if _norm_compare(student) == _norm_compare(correct):
            return GradeResult(
                is_correct=True, confidence=1.0, method="rule",
                message="答案正确",
            )

        core = _extract_core_answer(correct)
        if _norm_compare(student) == _norm_compare(core):
            return GradeResult(
                is_correct=True, confidence=1.0, method="rule",
                message="核心答案正确",
            )

        # 2. 集合答案
        student_set = _as_set(student)
        core_set = _as_set(core)
        if student_set is not None and core_set is not None:
            if student_set == core_set:
                return GradeResult(is_correct=True, confidence=1.0, method="rule",
                                   message="集合答案正确")
            return GradeResult(is_correct=False, confidence=1.0, method="rule",
                               message="集合答案有误", error_type="计算错误",
                               detail=f"正确答案：{core}")

        # 3. 代数等价（apex-math）
        if _judgeable_algebraic(student) and _judgeable_algebraic(correct) and core:
            try:
                from apex_math import are_equivalent, parse_expression
                u = parse_expression(student)
                c = parse_expression(correct)
                if bool(are_equivalent(u, c)):
                    return GradeResult(
                        is_correct=True, confidence=0.97, method="sympy",
                        message="代数等价正确",
                    )
            except Exception:  # noqa: BLE001
                pass

        # 4. 无法本地判定
        return GradeResult(
            is_correct=None, confidence=0.0, method="sympy",
            message="无法本地判定，建议使用 AI 辅助判分",
            needs_ai=True,
            detail=f"正确答案：{core}",
        )

    def judge_step(self, prev_expr: str, curr_expr: str,
                   variables: list[str] | None = None) -> GradeResult:
        """步骤等价校验（SymPy AST + 数值采样，<100ms）。

        策略（与 step_checker.check_step_equivalence 一致）：
        1. SymPy simplify 化简差值
        2. 数值随机采样验证
        3. 文本规范化回退
        """
        from .step_checker import check_step_equivalence

        variables = variables or ["x", "y", "z", "n", "a", "b", "c"]
        raw = check_step_equivalence(prev_expr, curr_expr, variables)
        return GradeResult(
            is_correct=raw.get("equivalent"),
            confidence=raw.get("confidence", 0.0),
            method=raw.get("method", "unknown"),
            message=raw.get("message"),
        )

    def judge_choice(self, student_answer: str, correct_options: str,
                     question_type: str = "single_choice") -> GradeResult:
        """选择题判分（字母集合比较，零 AI 成本）。

        - 单选：精确匹配
        - 多选：全对 / 漏选（部分分）/ 错选
        """
        standard = _choice_letters(correct_options)
        user = _choice_letters(student_answer)

        if not standard:
            return GradeResult(is_correct=None, confidence=1.0, method="rule",
                               message="题目缺少标准选项，无法判定")
        if not user:
            return GradeResult(is_correct=False, confidence=1.0, method="rule",
                               message="未作答")

        if user == standard:
            return GradeResult(is_correct=True, confidence=1.0, method="rule",
                               message="答案正确")

        if question_type == "multi_choice":
            if set(user) < set(standard):
                return GradeResult(
                    is_correct=False, confidence=1.0, method="rule",
                    message=f"漏选：正确答案是 {standard}，你选了 {user}（按高考规则可得部分分）",
                    error_type="漏选",
                )
            return GradeResult(
                is_correct=False, confidence=1.0, method="rule",
                message=f"有错选：正确答案是 {standard}，你选了 {user}",
                error_type="错选",
                detail=f"正确选项：{standard}",
            )

        return GradeResult(
            is_correct=False, confidence=1.0, method="rule",
            message=f"答案有误：正确答案是 {standard}，你选了 {user}",
            error_type="选择错误",
            detail=f"正确选项：{standard}",
        )

    def judge_text_condition(self, student_answer: str, correct_answer: str) -> GradeResult:
        """条件判断题型匹配（充分 / 必要 / 充要 等）。"""
        CONDITION_ORDER = {
            "充分不必要": "充分不必要", "充分非必要": "充分不必要",
            "必要不充分": "必要不充分", "必要非充分": "必要不充分",
            "既不充分也不必要": "既不充分也不必要", "既不充分又不必要": "既不充分也不必要",
            "既不充分也不必要条件": "既不充分也不必要", "非充分非必要": "既不充分也不必要",
            "充要": "充要", "充分必要": "充要", "充分必要条件": "充要",
            "充分不必要条件": "充分不必要", "必要不充分条件": "必要不充分",
        }

        def _norm(t: str) -> str:
            clean = _normalize_text(t.lower())
            for alias, norm in CONDITION_ORDER.items():
                if alias in clean:
                    return norm
            return clean

        if _norm(student_answer) == _norm(correct_answer):
            return GradeResult(is_correct=True, confidence=1.0, method="rule",
                               message="答案正确")
        return GradeResult(
            is_correct=False, confidence=1.0, method="rule",
            message=f"答案有误：正确答案是 {correct_answer}",
            error_type="判断错误",
            detail=f"正确答案：{correct_answer}",
        )

    def judge_answer(self, question_type: str,
                     student_answer: str,
                     correct_answer: str,
                     **kwargs) -> GradeResult:
        """统一入口：根据题型自动选择最优判分策略。

        参数：
        - question_type: "fill" | "single_choice" | "multi_choice" | "solution" | "judge"
        - student_answer: str
        - correct_answer: str
        - kwargs: 可选参数（如 question_object 用于 extra metadata）
        """
        student = (student_answer or "").strip()
        correct = (correct_answer or "").strip()

        # 选择题
        if question_type in _CHOICE_TYPES:
            return self.judge_choice(student, correct, question_type)

        # 解答题：必须 AI 介入
        if question_type == "solution":
            return GradeResult(
                is_correct=None, confidence=0.0, method="ai",
                message="解答题需 AI 按步骤评分",
                needs_ai=True,
                detail=correct,
            )

        # 条件判断题型
        CONDITION_TERMS = {"充分", "必要", "充要", "既不"}
        if any(t in student for t in CONDITION_TERMS) and any(t in correct for t in CONDITION_TERMS):
            return self.judge_text_condition(student, correct)

        # 填空题 / 其他：等价判定
        return self.check_equivalence(student, correct)
