"""按学习阶段过滤题目 —— 高一二不出没学到的内容。

依据 2025 新高考·人教A版（2019）标准进度：
  高一上  必修第一册：集合与常用逻辑用语 → 一元二次函数/方程/不等式 →
          函数概念与性质 → 指数/对数/幂函数 → 三角函数
  高一下  必修第二册：平面向量 → 复数 → 立体几何初步 → 统计 → 概率（古典/事件）
  高二上  选择性必修一：空间向量与立体几何 → 直线和圆 → 圆锥曲线（解析几何）
          + 选择性必修二·数列
  高二下  选择性必修二·导数 + 选择性必修三：计数原理 → 随机变量分布 → 成对数据分析
  高三    全部内容（总复习）

实现用"排除关键词"：题目的 category / sub_category / content 命中任一
未学关键词即排除。题库分类命名不统一（如"函数与导数"混装两个学段的内容），
关键词法能穿透分类把"高一能做的函数题"留下、把导数题滤掉。
学校进度有差异 → 阶段可随时在设置页自行调整。
"""

from __future__ import annotations

from typing import Any

from .auth import STAGES  # ("高一上","高一下","高二上","高二下","高三")

# 各阶段"还没学"的关键词（命中即排除）。高二下及高三不排除任何内容。
_NOT_YET: dict[str, tuple[str, ...]] = {
    "高一上": (
        # 必修二（高一下）
        "向量", "复数", "立体几何", "空间几何", "三视图", "统计", "概率", "频率分布", "抽样",
        # 选择性必修（高二）
        "数列", "等差", "等比", "导数", "切线", "极值", "单调性与导", "圆锥曲线", "椭圆",
        "双曲线", "抛物线", "解析几何", "直线与圆", "直线和圆", "空间向量",
        "排列", "组合", "二项式", "计数原理", "分布列", "期望", "方差", "正态", "回归", "独立性检验",
    ),
    "高一下": (
        # 选择性必修（高二）
        "空间向量", "数列", "等差", "等比", "导数", "切线方程", "极值", "圆锥曲线", "椭圆",
        "双曲线", "抛物线", "解析几何", "直线与圆", "直线和圆",
        "排列", "组合", "二项式", "计数原理", "分布列", "期望", "正态", "回归", "独立性检验",
    ),
    "高二上": (
        # 选择性必修二·导数 与 选择性必修三（高二下）
        "导数", "切线方程", "极值", "二阶导",
        "排列", "组合", "二项式", "计数原理", "分布列", "期望", "正态", "回归", "独立性检验",
    ),
    "高二下": (),
    "高三": (),
}


def current_stage() -> str:
    """当前请求用户的学习阶段；未登录/异常按高三（不过滤）。"""
    try:
        from apex_web.api.context import get_current_user
        user = get_current_user()
        stage = (user or {}).get("grade", "高三")
        return stage if stage in STAGES else "高三"
    except Exception:  # noqa: BLE001
        return "高三"


def forbidden_keywords(stage: str | None = None) -> tuple[str, ...]:
    stage = stage or current_stage()
    return _NOT_YET.get(stage, ())


def grade_filter_sql(stage: str | None = None) -> tuple[str, list[Any]]:
    """生成排除未学内容的 SQL 片段（AND 进 WHERE），无过滤时返回 ("", [])。

    用法::
        clause, params = grade_filter_sql()
        sql = f"SELECT id FROM questions WHERE parent_id IS NULL{clause} ..."
    """
    kws = forbidden_keywords(stage)
    if not kws:
        return "", []
    parts = []
    params: list[Any] = []
    for kw in kws:
        parts.append("(category NOT LIKE ? AND COALESCE(sub_category,'') NOT LIKE ? AND content NOT LIKE ?)")
        like = f"%{kw}%"
        params.extend([like, like, like])
    return " AND " + " AND ".join(parts), params


def question_allowed(category: str, sub_category: str, content: str,
                     stage: str | None = None) -> bool:
    """Python 侧判定（用于内存中的题目列表过滤）。"""
    kws = forbidden_keywords(stage)
    if not kws:
        return True
    haystack = f"{category or ''}|{sub_category or ''}|{content or ''}"
    return not any(kw in haystack for kw in kws)


def allowed_topics(stage: str | None = None, topics: list[str] | None = None) -> list[str]:
    """按阶段过滤 AI 训练舱的可选主题列表。"""
    topics = topics or [
        "函数与导数", "三角函数", "数列与不等式", "立体几何",
        "平面解析几何", "概率统计", "推理与证明", "基本初等函数", "向量",
    ]
    stage = stage or current_stage()
    kws = _NOT_YET.get(stage, ())
    if not kws:
        return topics
    out = []
    for t in topics:
        # 主题名整体命中未学关键词则隐藏；"函数与导数"在高一显示为"函数"由前端处理
        if t == "函数与导数" and stage in ("高一上", "高一下", "高二上"):
            out.append("函数")
            continue
        if t == "数列与不等式" and stage in ("高一上", "高一下"):
            out.append("不等式")
            continue
        if any(kw in t for kw in kws):
            continue
        out.append(t)
    return out
