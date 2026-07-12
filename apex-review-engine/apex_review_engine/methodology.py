"""解题方法论提炼（复盘视角）。

从本期实际用到的解题方法中，提炼出几条「通用解题方法/原则」，沉淀为可复用的方法论。
纯关键词识别 + 原则映射表——确定性、瞬时，这类聚合统计不需要模型。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud

from .models import Period
from .statistics import period_attempts

# 始终给出的通用原则。
_GENERIC_PRINCIPLES = [
    "定义域优先原则：做任何函数题先写定义域",
    "结果检验三步法：代回去、看范围、想特例",
]

# 解题方法关键词 → 方法名（原 apex-classifier 规则表，包已裁撤，规则内联）。
_METHOD_KEYWORDS: dict[str, str] = {
    "分离参数": "分离参数",
    "数形结合": "数形结合",
    "分类讨论": "分类讨论",
    "换元": "换元法",
    "构造函数": "构造法",
    "构造": "构造法",
    "配方": "配方法",
    "待定系数": "待定系数法",
    "数学归纳": "数学归纳法",
    "反证": "反证法",
    "放缩": "放缩法",
    "整体代换": "整体代换",
    "辅助角": "辅助角公式",
    "辅助线": "作辅助线",
    "向量法": "向量法",
    "坐标法": "坐标法",
    "参数方程": "参数方程",
    "点差法": "点差法",
    "错位相减": "错位相减法",
    "裂项": "裂项相消法",
    "设而不求": "设而不求",
    "特殊值": "特殊值法",
    "因式分解": "因式分解法",
    "排除": "排除法",
}

# 方法 → 原则性表述。
_METHOD_PRINCIPLE: dict[str, str] = {
    "分类讨论": "含参问题分类法：先看最高次项系数是否为 0，再按对称轴/判别式分类",
    "数形结合": "数形结合原则：复杂问题先画图，从直观找突破口",
    "换元法": "换元化简原则：结构复杂时先换元降阶",
    "分离参数": "分离参数原则：恒成立/有解问题分离参数后求最值",
    "配方法": "配方求最值原则：二次结构优先配方",
    "数学归纳法": "归纳证明原则：与正整数 n 有关的命题先猜后证",
    "构造法": "构造法原则：直接求解困难时构造辅助对象",
    "向量法": "向量法原则：几何关系可坐标化/向量化处理",
    "待定系数法": "待定系数原则：形式已知时设系数再求解",
    "放缩法": "放缩原则：不等式证明适当放缩，注意放缩的度",
}


def _identify_methods(text: str) -> list[str]:
    """从文本识别解题方法（去重，保序）。"""
    text = text or ""
    found: list[str] = []
    for keyword, method in _METHOD_KEYWORDS.items():
        if keyword in text and method not in found:
            found.append(method)
    return found


def _methods_for_question(db: Database, question_id: int) -> list[str]:
    """识别某题用到的解题方法（综合题面与各解法）。"""
    q = questions_crud.get(db, question_id)
    if q is None:
        return []
    texts = [q.content]
    for sol in solutions_crud.list_for_question(db, question_id):
        texts.append(f"{sol.method_name} {sol.method_category} {sol.content}")
    found: list[str] = []
    for t in texts:
        for m in _identify_methods(t):
            if m not in found:
                found.append(m)
    return found


def extract_period_methodology(db: Database, period: Period, *, top: int = 3) -> list[str]:
    """提炼本期的通用解题方法论。

    Args:
        db: 数据库。
        period: 复盘周期。
        top: 取使用最多的前几种方法对应的原则。

    Returns:
        方法论表述列表（含通用原则 + 本期高频方法对应原则）。
    """
    attempts = period_attempts(db, period)
    method_counts: dict[str, int] = {}
    for qid in {a.question_id for a in attempts}:
        for method in _methods_for_question(db, qid):
            method_counts[method] = method_counts.get(method, 0) + 1

    top_methods = [m for m, _ in sorted(method_counts.items(), key=lambda kv: kv[1], reverse=True)]
    principles: list[str] = list(_GENERIC_PRINCIPLES)
    for method in top_methods[:top]:
        principle = _METHOD_PRINCIPLE.get(method)
        if principle and principle not in principles:
            principles.append(principle)
    return principles
