"""题型分类器：自动判断题型并选择最优校验策略。"""

from __future__ import annotations

import re

from .models import ClassificationResult, ProblemType, VerificationStrategy

# 题型 -> 校验策略（依据规格中的策略表）。
_STRATEGY: dict[ProblemType, VerificationStrategy] = {
    ProblemType.ALGEBRA_SIMPLIFY: VerificationStrategy.SYMPY_ONLY,
    ProblemType.SOLVE_EQUATION: VerificationStrategy.SYMPY_ONLY,
    ProblemType.CALCULUS: VerificationStrategy.SYMPY_ONLY,
    ProblemType.SEQUENCE: VerificationStrategy.SYMPY_ONLY,
    ProblemType.TRIGONOMETRY: VerificationStrategy.SYMPY_ONLY,
    ProblemType.ANALYTIC_GEOMETRY: VerificationStrategy.SYMPY_ONLY,
    ProblemType.INEQUALITY_PROOF: VerificationStrategy.SYMPY_AND_AI,
    ProblemType.WORD_PROBLEM: VerificationStrategy.SYMPY_AND_AI,
    ProblemType.GEOMETRY_PROOF: VerificationStrategy.AI_ONLY,
    ProblemType.CONSTRUCTION: VerificationStrategy.AI_ONLY,
    ProblemType.INDUCTION: VerificationStrategy.AI_ONLY,
    ProblemType.UNKNOWN: VerificationStrategy.SYMPY_AND_AI,
}

# 关键词规则：按优先级从上到下匹配，命中即返回。
_RULES: list[tuple[ProblemType, list[str]]] = [
    (ProblemType.INDUCTION, ["数学归纳法", "归纳假设", "归纳法", "n=k", "n=k+1"]),
    (ProblemType.CONSTRUCTION, ["构造", "辅助线", "辅助函数", "构造函数"]),
    (ProblemType.INDUCTION, ["归纳"]),
    (ProblemType.GEOMETRY_PROOF, ["证明", "垂直", "平行", "全等", "相似", "共线", "共圆", "中点", "角平分线"]),
    (ProblemType.GEOMETRY_PROOF, ["求证", "垂直", "平行", "全等", "相似"]),
    (ProblemType.INEQUALITY_PROOF, ["证明", "不等式", "≥", "≤", ">", "<", "恒成立"]),
    (ProblemType.INEQUALITY_PROOF, ["证明", "不等"]),
    (ProblemType.CALCULUS, ["求导", "导数", "微分", "导函数"]),
    (ProblemType.CALCULUS, ["积分", "原函数", "定积分", "不定积分"]),
    (ProblemType.CALCULUS, ["极限", "lim", "趋近", "趋于"]),
    (ProblemType.CALCULUS, ["单调", "极值", "最值"], ),  # 导数应用
    (ProblemType.SEQUENCE, ["数列", "通项", "前n项和", "等差", "等比", "递推", "S_n", "a_n"]),
    (ProblemType.TRIGONOMETRY, ["三角", "恒等变换", "sin", "cos", "tan"]),
    (ProblemType.ANALYTIC_GEOMETRY, ["椭圆", "双曲线", "抛物线", "圆锥曲线", "焦点", "离心率", "准线"]),
    (ProblemType.ANALYTIC_GEOMETRY, ["直线", "圆", "斜率", "切线", "弦", "坐标"]),
    (ProblemType.SOLVE_EQUATION, ["解方程", "方程", "求根", "解不等式", "求解", "解集"]),
    (ProblemType.WORD_PROBLEM, ["利润", "成本", "销售", "速度", "时间", "面积最大", "应用", "某商品", "甲乙"]),
    (ProblemType.ALGEBRA_SIMPLIFY, ["化简", "计算", "求值", "展开", "因式分解"]),
]


def classify(problem_text: str) -> ClassificationResult:
    """对题目文本进行题型分类。

    Args:
        problem_text: 题干文本。

    Returns:
        :class:`ClassificationResult`，含题型、校验策略、置信度与命中关键词。

    Examples:
        >>> classify("求函数 f(x)=x^3 的导数").problem_type.value
        '微积分'
        >>> classify("证明 √2 是无理数").strategy.value
        '纯AI逻辑核查'
    """
    text = problem_text or ""
    lowered = text.lower()

    for entry in _RULES:
        ptype, keywords = entry[0], entry[1]
        matched = [kw for kw in keywords if kw.lower() in lowered]
        # 证明类需要「证明/求证」关键词与领域关键词同时出现。
        if ptype in (ProblemType.GEOMETRY_PROOF, ProblemType.INEQUALITY_PROOF):
            has_proof = any(k in text for k in ("证明", "求证", "证："))
            domain_hits = [m for m in matched if m not in ("证明", "求证")]
            if has_proof and domain_hits:
                conf = min(1.0, 0.7 + 0.1 * len(domain_hits))
                return ClassificationResult(ptype, _STRATEGY[ptype], conf, matched)
            continue
        if matched:
            conf = min(1.0, 0.6 + 0.15 * len(matched))
            return ClassificationResult(ptype, _STRATEGY[ptype], conf, matched)

    # 兜底：含"证明/求证"但未匹配具体领域的一般性证明题（如数论证明），转 AI 逻辑核查。
    if any(k in text for k in ("证明", "求证", "证：")):
        return ClassificationResult(
            ProblemType.GEOMETRY_PROOF, VerificationStrategy.AI_ONLY, 0.5, ["证明"]
        )

    return ClassificationResult(
        ProblemType.UNKNOWN, _STRATEGY[ProblemType.UNKNOWN], 0.3, []
    )


def strategy_for(problem_type: ProblemType) -> VerificationStrategy:
    """返回某题型对应的校验策略。"""
    return _STRATEGY.get(problem_type, VerificationStrategy.SYMPY_AND_AI)


def needs_ai(problem_type: ProblemType) -> bool:
    """该题型是否需要 AI 参与校验。"""
    return strategy_for(problem_type) in (
        VerificationStrategy.SYMPY_AND_AI,
        VerificationStrategy.AI_ONLY,
    )


def can_verify_locally(problem_type: ProblemType) -> bool:
    """该题型是否可纯本地（SymPy）校验。"""
    return strategy_for(problem_type) in (
        VerificationStrategy.SYMPY_ONLY,
        VerificationStrategy.SYMPY_AND_AI,
    )


_WORD_RE = re.compile(r"[A-Za-z一-鿿]+")
