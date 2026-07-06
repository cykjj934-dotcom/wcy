"""方法识别与频率统计。

复用 apex-classifier 的 ``extract_methods`` 做关键词识别，并补充少量规格要求但分类器
未覆盖的方法。每种方法归入代数类/几何类/通用类，并统计其在题库中的使用频率。
"""

from __future__ import annotations

import re

from apex_classifier import extract_methods as _classifier_methods
from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud

from .exceptions import UnknownMethodError
from .models import MethodCategory, MethodInfo, MethodUsage

# 方法目录：名称 → 信息（名称对齐 apex-classifier 的输出，便于识别后直接归类）。
METHOD_CATALOG: dict[str, MethodInfo] = {
    # 代数类
    "换元法": MethodInfo("换元法", MethodCategory.ALGEBRA, "引入新变量简化结构", "复杂表达式、复合函数、根式"),
    "配方法": MethodInfo("配方法", MethodCategory.ALGEBRA, "配成完全平方", "二次函数最值、求范围"),
    "因式分解法": MethodInfo("因式分解法", MethodCategory.ALGEBRA, "拆成因式乘积", "解方程、化简、求零点"),
    "待定系数法": MethodInfo("待定系数法", MethodCategory.ALGEBRA, "设未知系数再求解", "求函数解析式、数列通项"),
    "分类讨论": MethodInfo("分类讨论", MethodCategory.ALGEBRA, "按参数/区间分情况", "含参问题、绝对值、分段"),
    "分离参数": MethodInfo("分离参数", MethodCategory.ALGEBRA, "把参数分离后求最值", "恒成立、有解问题"),
    "整体代换": MethodInfo("整体代换", MethodCategory.ALGEBRA, "把整体当成一个量", "结构重复的式子"),
    "放缩法": MethodInfo("放缩法", MethodCategory.ALGEBRA, "适当放大或缩小", "不等式证明、数列求和估计"),
    "裂项相消法": MethodInfo("裂项相消法", MethodCategory.ALGEBRA, "拆项后相互抵消", "数列求和"),
    "错位相减法": MethodInfo("错位相减法", MethodCategory.ALGEBRA, "错位相减消项", "等差×等比数列求和"),
    "辅助角公式": MethodInfo("辅助角公式", MethodCategory.ALGEBRA, "asinx+bcosx 合一", "三角函数化简求最值"),
    # 几何类
    "数形结合": MethodInfo("数形结合", MethodCategory.GEOMETRY, "用图像辅助分析", "方程根的个数、最值、不等式"),
    "作辅助线": MethodInfo("作辅助线", MethodCategory.GEOMETRY, "添加辅助线构造关系", "平面几何、立体几何证明"),
    "坐标法": MethodInfo("坐标法", MethodCategory.GEOMETRY, "建系用坐标计算", "解析几何、立体几何"),
    "向量法": MethodInfo("向量法", MethodCategory.GEOMETRY, "用向量表示与运算", "几何证明、夹角与距离"),
    "参数方程": MethodInfo("参数方程", MethodCategory.GEOMETRY, "引入参数描述曲线", "解析几何、轨迹"),
    "点差法": MethodInfo("点差法", MethodCategory.GEOMETRY, "两点作差求斜率", "圆锥曲线中点弦"),
    "设而不求": MethodInfo("设而不求", MethodCategory.GEOMETRY, "设交点坐标整体处理", "直线与曲线相交"),
    "几何变换": MethodInfo("几何变换", MethodCategory.GEOMETRY, "平移/对称/旋转", "图形性质、最值"),
    # 通用类
    "特殊值法": MethodInfo("特殊值法", MethodCategory.GENERAL, "代入特殊值排除/验证", "选择填空、猜想验证"),
    "排除法": MethodInfo("排除法", MethodCategory.GENERAL, "逐一排除错误选项", "选择题"),
    "反证法": MethodInfo("反证法", MethodCategory.GENERAL, "假设反面导出矛盾", "存在性/唯一性证明"),
    "数学归纳法": MethodInfo("数学归纳法", MethodCategory.GENERAL, "递推证明命题", "与正整数 n 有关的命题"),
    "构造法": MethodInfo("构造法", MethodCategory.GENERAL, "构造辅助对象", "存在性、不等式、数列"),
}

# 分类器未覆盖的方法的补充关键词。
_EXTRA_KEYWORDS: dict[str, str] = {
    "因式分解": "因式分解法",
    "排除": "排除法",
    "几何变换": "几何变换",
    "平移": "几何变换",
    "对称变换": "几何变换",
}


def categorize_method(method: str) -> MethodCategory:
    """返回某方法的大类（未知方法归通用类）。

    Examples:
        >>> categorize_method("换元法") is MethodCategory.ALGEBRA
        True
    """
    info = METHOD_CATALOG.get(method)
    return info.category if info else MethodCategory.GENERAL


def method_info(method: str) -> MethodInfo:
    """返回方法详情。

    Raises:
        UnknownMethodError: 不在目录中的方法名。
    """
    info = METHOD_CATALOG.get(method)
    if info is None:
        raise UnknownMethodError(
            f"未知解题方法：{method!r}。修复建议：使用 METHOD_CATALOG 中已登记的方法名。"
        )
    return info


def identify_methods(text: str) -> list[str]:
    """从文本识别解题方法（去重，保序）。

    在 apex-classifier 的识别基础上补充因式分解/排除/几何变换等。

    Args:
        text: 题面/解法文本。

    Returns:
        识别出的方法名列表。

    Examples:
        >>> identify_methods("先因式分解再分类讨论")
        ['分类讨论', '因式分解法']
    """
    text = text or ""
    found: list[str] = list(_classifier_methods(text))
    for keyword, method in _EXTRA_KEYWORDS.items():
        if re.search(keyword, text) and method not in found:
            found.append(method)
    return found


def methods_for_question(db: Database, question_id: int) -> list[str]:
    """识别某题用到的解题方法（综合题面与各解法）。"""
    q = questions_crud.get(db, question_id)
    if q is None:
        return []
    texts = [q.content]
    for sol in solutions_crud.list_for_question(db, question_id):
        texts.append(f"{sol.method_name} {sol.method_category} {sol.content}")
    found: list[str] = []
    for t in texts:
        for m in identify_methods(t):
            if m not in found:
                found.append(m)
    return found


def method_frequency(db: Database, *, category: str | None = None) -> list[MethodUsage]:
    """统计题库中各解题方法的使用频率（按使用次数降序）。

    Args:
        db: 数据库。
        category: 仅统计某一级分类的题目；None 为全库。

    Returns:
        :class:`MethodUsage` 列表（含次数、题目 id、频率占比）。
    """
    if category:
        questions = questions_crud.list_by_category(db, category)
    else:
        rows = db.query_all("SELECT id FROM questions ORDER BY id")
        questions = [questions_crud.get(db, int(r["id"])) for r in rows]
        questions = [q for q in questions if q is not None]

    usage: dict[str, MethodUsage] = {}
    total = 0
    for q in questions:
        if q.id is None:
            continue
        for method in methods_for_question(db, q.id):
            total += 1
            mu = usage.get(method)
            if mu is None:
                mu = MethodUsage(name=method, category=categorize_method(method))
                usage[method] = mu
            mu.count += 1
            if q.id not in mu.question_ids:
                mu.question_ids.append(q.id)

    for mu in usage.values():
        mu.frequency = round(mu.count / total, 4) if total else 0.0
    return sorted(usage.values(), key=lambda m: m.count, reverse=True)
