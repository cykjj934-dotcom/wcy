"""内置高中数学知识点层级树。

以嵌套字典表达三级层级（一级分类 → 二级分类 → 三级知识点）。每个节点带
名称、描述、重要程度（高考占比近似）、难度系数与前置知识点。作为题目
自动归类与知识图谱的基准。
"""

from __future__ import annotations

from typing import Any, Callable

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.models import KnowledgeTag

# 一级 / 二级 / 三级 嵌套结构。
# 对齐新高考「7 大核心知识模块」，括号内为各模块权重（高考占比近似）：
# 基础工具(1) / 函数与导数(3) / 数列与不等式(2) / 立体几何(2) /
# 平面解析几何(3) / 概率统计(2) / 推理与证明(1)。三角函数作为「函数」的一类
# 并入「函数与导数」模块（高考必考，不可缺），共 74 个三级知识点。
# 注意：所有节点 name 必须全局唯一（_top_category 以 name 回溯父链）。
KNOWLEDGE_TREE: list[dict[str, Any]] = [
    # ============================ 1. 基础工具（权重1，7 知识点）============================
    {
        "name": "基础工具", "importance": 0.5, "difficulty": 0.25,
        "description": "集合、常用逻辑用语、复数、平面向量等通用工具。",
        "children": [
            {"name": "集合", "importance": 0.5, "difficulty": 0.2, "children": [
                {"name": "集合的概念与表示", "importance": 0.4, "difficulty": 0.2},
                {"name": "集合的运算", "importance": 0.6, "difficulty": 0.3},
            ]},
            {"name": "常用逻辑用语", "importance": 0.5, "difficulty": 0.3, "children": [
                {"name": "充分条件与必要条件", "importance": 0.6, "difficulty": 0.4},
                {"name": "全称量词与存在量词", "importance": 0.4, "difficulty": 0.3},
            ]},
            {"name": "复数", "importance": 0.5, "difficulty": 0.3, "children": [
                {"name": "复数的四则运算", "importance": 0.6, "difficulty": 0.3},
                {"name": "复数的几何意义", "importance": 0.4, "difficulty": 0.3},
            ]},
            {"name": "平面向量基础", "importance": 0.6, "difficulty": 0.4, "children": [
                {"name": "平面向量数量积", "importance": 0.7, "difficulty": 0.4},
            ]},
        ],
    },
    # ========================= 2. 函数与导数（权重3，16 知识点）=========================
    {
        "name": "函数与导数", "importance": 0.95, "difficulty": 0.7,
        "description": "分值占比最高、压轴重灾区：函数性质、初等函数、导数及其应用。",
        "children": [
            {"name": "函数概念与性质", "importance": 0.9, "difficulty": 0.5, "children": [
                {"name": "函数的定义域与值域", "importance": 0.7, "difficulty": 0.4},
                {"name": "函数的单调性", "importance": 0.9, "difficulty": 0.5},
                {"name": "函数的奇偶性", "importance": 0.8, "difficulty": 0.4},
                {"name": "函数的周期性与对称性", "importance": 0.7, "difficulty": 0.6},
            ]},
            {"name": "基本初等函数", "importance": 0.8, "difficulty": 0.5, "children": [
                {"name": "指数函数", "importance": 0.7, "difficulty": 0.5},
                {"name": "对数函数", "importance": 0.7, "difficulty": 0.5},
                {"name": "幂函数", "importance": 0.5, "difficulty": 0.4},
                {"name": "函数的图象与零点", "importance": 0.8, "difficulty": 0.6},
            ]},
            {"name": "三角函数", "importance": 0.85, "difficulty": 0.6, "children": [
                {"name": "三角恒等变换", "importance": 0.8, "difficulty": 0.6},
                {"name": "和差角与二倍角公式", "importance": 0.8, "difficulty": 0.6},
                {"name": "正弦型函数的图象与性质", "importance": 0.8, "difficulty": 0.5},
                {"name": "解三角形", "importance": 0.85, "difficulty": 0.6},
            ]},
            {"name": "导数的运算", "importance": 0.8, "difficulty": 0.5, "children": [
                {"name": "导数的概念与几何意义", "importance": 0.8, "difficulty": 0.5},
                {"name": "求导法则与复合函数求导", "importance": 0.8, "difficulty": 0.5},
            ]},
            {"name": "导数的应用", "importance": 0.95, "difficulty": 0.9, "children": [
                {"name": "导数与函数单调性", "importance": 0.9, "difficulty": 0.7},
                {"name": "导数与极值最值", "importance": 0.9, "difficulty": 0.8},
                {"name": "恒成立与能成立问题", "importance": 0.9, "difficulty": 0.9},
                {"name": "函数零点与方程根", "importance": 0.85, "difficulty": 0.9},
                {"name": "导数中的含参讨论", "importance": 0.9, "difficulty": 0.95},
                {"name": "不等式证明与放缩", "importance": 0.85, "difficulty": 0.95},
            ]},
        ],
    },
    # ======================= 3. 数列与不等式（权重2，9 知识点）=======================
    {
        "name": "数列与不等式", "importance": 0.8, "difficulty": 0.6,
        "description": "大题必考；含参讨论与综合是难点。",
        "children": [
            {"name": "数列", "importance": 0.8, "difficulty": 0.6, "children": [
                {"name": "等差数列", "importance": 0.8, "difficulty": 0.5},
                {"name": "等比数列", "importance": 0.8, "difficulty": 0.5},
                {"name": "数列的递推与通项", "importance": 0.8, "difficulty": 0.7},
                {"name": "错位相减法求和", "importance": 0.7, "difficulty": 0.7},
                {"name": "裂项相消法求和", "importance": 0.7, "difficulty": 0.6},
            ]},
            {"name": "不等式", "importance": 0.7, "difficulty": 0.6, "children": [
                {"name": "基本(均值)不等式", "importance": 0.8, "difficulty": 0.6},
                {"name": "一元二次不等式", "importance": 0.6, "difficulty": 0.4},
                {"name": "含参不等式与恒成立", "importance": 0.7, "difficulty": 0.7},
                {"name": "数列与不等式综合", "importance": 0.7, "difficulty": 0.85},
            ]},
        ],
    },
    # =========================== 4. 立体几何（权重2，9 知识点）===========================
    {
        "name": "立体几何", "importance": 0.8, "difficulty": 0.65,
        "description": "向量法是核心得分手段；外接球内切球易丢分。",
        "children": [
            {"name": "空间几何体", "importance": 0.7, "difficulty": 0.5, "children": [
                {"name": "空间几何体的表面积与体积", "importance": 0.7, "difficulty": 0.5},
                {"name": "外接球与内切球", "importance": 0.7, "difficulty": 0.8},
            ]},
            {"name": "空间位置关系", "importance": 0.8, "difficulty": 0.6, "children": [
                {"name": "直线与平面平行", "importance": 0.7, "difficulty": 0.5},
                {"name": "直线与平面垂直", "importance": 0.8, "difficulty": 0.6},
                {"name": "平面与平面的位置关系", "importance": 0.7, "difficulty": 0.6},
            ]},
            {"name": "空间向量与立体几何", "importance": 0.85, "difficulty": 0.7, "children": [
                {"name": "异面直线所成角", "importance": 0.8, "difficulty": 0.7},
                {"name": "直线与平面所成角", "importance": 0.8, "difficulty": 0.7},
                {"name": "二面角", "importance": 0.85, "difficulty": 0.75},
                {"name": "空间距离", "importance": 0.7, "difficulty": 0.7},
            ]},
        ],
    },
    # ======================== 5. 平面解析几何（权重3，10 知识点）========================
    {
        "name": "平面解析几何", "importance": 0.9, "difficulty": 0.8,
        "description": "计算量大、压轴第二题：直线圆、圆锥曲线及其综合。",
        "children": [
            {"name": "直线与圆", "importance": 0.7, "difficulty": 0.5, "children": [
                {"name": "直线的方程", "importance": 0.6, "difficulty": 0.4},
                {"name": "圆的方程", "importance": 0.6, "difficulty": 0.4},
                {"name": "直线与圆的位置关系", "importance": 0.7, "difficulty": 0.5},
            ]},
            {"name": "圆锥曲线", "importance": 0.9, "difficulty": 0.75, "children": [
                {"name": "椭圆", "importance": 0.9, "difficulty": 0.7},
                {"name": "双曲线", "importance": 0.8, "difficulty": 0.7},
                {"name": "抛物线", "importance": 0.8, "difficulty": 0.7},
                {"name": "离心率问题", "importance": 0.85, "difficulty": 0.75},
            ]},
            {"name": "圆锥曲线综合", "importance": 0.9, "difficulty": 0.9, "children": [
                {"name": "弦长与面积", "importance": 0.85, "difficulty": 0.85},
                {"name": "定点与定值", "importance": 0.85, "difficulty": 0.9},
                {"name": "最值与取值范围", "importance": 0.85, "difficulty": 0.9},
            ]},
        ],
    },
    # =========================== 6. 概率统计（权重2，12 知识点）===========================
    {
        "name": "概率统计", "importance": 0.75, "difficulty": 0.6,
        "description": "新背景题多、审题是关键；含冷门易丢分考点。",
        "children": [
            {"name": "概率", "importance": 0.75, "difficulty": 0.6, "children": [
                {"name": "古典概型", "importance": 0.6, "difficulty": 0.4},
                {"name": "条件概率", "importance": 0.7, "difficulty": 0.7},
                {"name": "全概率公式", "importance": 0.6, "difficulty": 0.7},
                {"name": "事件的独立性", "importance": 0.6, "difficulty": 0.5},
            ]},
            {"name": "随机变量及其分布", "importance": 0.8, "difficulty": 0.65, "children": [
                {"name": "离散型随机变量分布列", "importance": 0.8, "difficulty": 0.6},
                {"name": "二项分布", "importance": 0.7, "difficulty": 0.6},
                {"name": "超几何分布", "importance": 0.6, "difficulty": 0.6},
                {"name": "正态分布", "importance": 0.6, "difficulty": 0.5},
                {"name": "期望与方差", "importance": 0.8, "difficulty": 0.65},
            ]},
            {"name": "统计", "importance": 0.6, "difficulty": 0.5, "children": [
                {"name": "抽样与统计图表", "importance": 0.5, "difficulty": 0.4},
                {"name": "成对数据的相关系数", "importance": 0.6, "difficulty": 0.5},
                {"name": "一元线性回归", "importance": 0.6, "difficulty": 0.6},
            ]},
        ],
    },
    # ========================== 7. 推理与证明（权重1，7 知识点）==========================
    {
        "name": "推理与证明", "importance": 0.5, "difficulty": 0.6,
        "description": "数学归纳法等选考内容；证明方法与逻辑训练。",
        "children": [
            {"name": "合情推理与演绎推理", "importance": 0.4, "difficulty": 0.4, "children": [
                {"name": "归纳推理", "importance": 0.4, "difficulty": 0.4},
                {"name": "类比推理", "importance": 0.4, "difficulty": 0.4},
            ]},
            {"name": "直接证明与间接证明", "importance": 0.5, "difficulty": 0.6, "children": [
                {"name": "综合法与分析法", "importance": 0.5, "difficulty": 0.5},
                {"name": "反证法", "importance": 0.5, "difficulty": 0.6},
            ]},
            {"name": "数学归纳法", "importance": 0.6, "difficulty": 0.7, "children": [
                {"name": "数学归纳法的应用", "importance": 0.6, "difficulty": 0.7},
            ]},
            {"name": "不等式选讲", "importance": 0.4, "difficulty": 0.6, "children": [
                {"name": "不等式的证明方法", "importance": 0.4, "difficulty": 0.6},
                {"name": "绝对值不等式", "importance": 0.4, "difficulty": 0.5},
            ]},
        ],
    },
]


def get_knowledge_tree() -> list[dict[str, Any]]:
    """返回内置知识点树（嵌套结构的拷贝）。"""
    return [dict(node) for node in KNOWLEDGE_TREE]


def iter_flat(
    tree: list[dict[str, Any]] | None = None,
) -> list[tuple[dict[str, Any], str | None, int]]:
    """把树展平为 ``(节点, 父节点名, 层级)`` 列表（前序遍历）。"""
    tree = tree if tree is not None else KNOWLEDGE_TREE
    result: list[tuple[dict[str, Any], str | None, int]] = []

    def _walk(nodes: list[dict[str, Any]], parent: str | None, level: int) -> None:
        for node in nodes:
            result.append((node, parent, level))
            _walk(node.get("children", []), node["name"], level + 1)

    _walk(tree, None, 1)
    return result


def count_nodes(tree: list[dict[str, Any]] | None = None) -> int:
    """统计知识点总数。"""
    return len(iter_flat(tree))


def seed_knowledge(
    db: Database,
    *,
    progress_callback: Callable[[int, str], None] | None = None,
) -> dict[str, int]:
    """把内置知识点树写入数据库，建立层级 parent_id 关系。

    幂等：按名称去重，已存在的知识点不会重复插入。

    Args:
        db: 数据库。
        progress_callback: 可选进度回调 ``(percent, text)``。

    Returns:
        ``{知识点名: 知识点 id}`` 映射，供题目关联使用。
    """
    flat = iter_flat()
    total = len(flat)
    name_to_id: dict[str, int] = {}

    # 已存在的先纳入映射，保证幂等与跨调用一致。
    for node, _parent, _level in flat:
        existing = knowledge_crud.find_by_name(db, node["name"])
        if existing is not None:
            name_to_id[node["name"]] = existing.id  # type: ignore[assignment]

    for idx, (node, parent_name, level) in enumerate(flat):
        if node["name"] in name_to_id:
            continue
        parent_id = name_to_id.get(parent_name) if parent_name else None
        top_category = _top_category(node["name"], flat)
        kid = knowledge_crud.create(
            db,
            KnowledgeTag(
                name=node["name"],
                category=top_category,
                description=node.get("description", ""),
                parent_id=parent_id,
                importance=float(node.get("importance", 0.5)),
            ),
        )
        name_to_id[node["name"]] = kid
        if progress_callback and total:
            progress_callback(int((idx + 1) / total * 100), f"导入知识点：{node['name']}")

    return name_to_id


def _top_category(name: str, flat: list[tuple[dict[str, Any], str | None, int]]) -> str:
    """回溯某知识点所属的一级分类名。"""
    parents = {n["name"]: p for n, p, _ in flat}
    current = name
    while parents.get(current):
        current = parents[current]  # type: ignore[assignment]
    return current
