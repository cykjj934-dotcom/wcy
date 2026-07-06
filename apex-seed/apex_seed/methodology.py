"""内置各章节解题方法论模板。

为每个一级分类提供常用解题方法框架、适用场景与典型例题提示。用户可在此
基础上补充完善。方法论以 JSON 形式存入系统配置表，供 UI 展示。
"""

from __future__ import annotations

import json
from typing import Any

from apex_db import Database
from apex_db.crud import reviews as reviews_crud

METHODOLOGIES: dict[str, list[dict[str, str]]] = {
    "函数": [
        {"name": "定义域优先", "when": "处理任何函数问题前先定义域",
         "example": "求 f(x)=lg(x-1) 的单调区间时先限定 x>1"},
        {"name": "数形结合", "when": "比较大小、求零点个数、解含参问题",
         "example": "用图象判断方程 f(x)=k 的解的个数"},
        {"name": "换元化简", "when": "复合函数、含根式或指对结构",
         "example": "令 t=2^x 把指数方程化为二次方程"},
    ],
    "三角函数": [
        {"name": "化为单角", "when": "三角恒等变换求值",
         "example": "用和差角公式把 sin(A+B) 拆开"},
        {"name": "辅助角公式", "when": "asinx+bcosx 型化为一个正弦",
         "example": "sinx+√3cosx = 2sin(x+π/3)"},
        {"name": "正余弦定理选择", "when": "解三角形，已知边角组合决定用哪个定理",
         "example": "已知两边及夹角用余弦定理求第三边"},
    ],
    "数列": [
        {"name": "求通项三法", "when": "由递推求通项",
         "example": "累加法 / 累乘法 / 构造等比数列"},
        {"name": "错位相减", "when": "等差×等比 型求和",
         "example": "求 Σ n·2^n"},
        {"name": "裂项相消", "when": "分式型求和",
         "example": "1/(n(n+1)) = 1/n - 1/(n+1)"},
    ],
    "不等式": [
        {"name": "基本不等式配凑", "when": "求最值且能凑出定值乘积/和",
         "example": "x+1/x≥2 需 x>0 且取等条件"},
        {"name": "分离参数", "when": "恒成立求参数范围",
         "example": "把 a≤g(x) 转化为 a≤min g(x)"},
    ],
    "立体几何": [
        {"name": "建系向量法", "when": "求二面角、线面角、距离",
         "example": "建立空间直角坐标系，用法向量求二面角"},
        {"name": "几何法找角", "when": "证明平行垂直、传统求角",
         "example": "三垂线定理找二面角的平面角"},
    ],
    "解析几何": [
        {"name": "设而不求", "when": "直线与圆锥曲线相交的弦长/中点问题",
         "example": "联立后用韦达定理表示 x1+x2、x1x2"},
        {"name": "点差法", "when": "中点弦斜率问题",
         "example": "两式相减得到中点与斜率关系"},
        {"name": "参数方程", "when": "椭圆/抛物线上动点问题",
         "example": "椭圆用 (acosθ, bsinθ) 参数化"},
    ],
    "导数": [
        {"name": "定义域+求导+列表", "when": "研究单调性与极值的标准流程",
         "example": "f'(x)=0 求驻点，列表判断符号"},
        {"name": "分离参数", "when": "含参恒成立、零点个数",
         "example": "把 a 分离到一侧，研究另一侧函数最值"},
        {"name": "构造函数", "when": "证明不等式",
         "example": "令 g(x)=f(x)-x，证 g(x)≥0"},
    ],
    "向量": [
        {"name": "基底法", "when": "用两个不共线向量表示其他向量",
         "example": "把目标向量用 a、b 线性表示"},
        {"name": "坐标法", "when": "数量积、夹角、垂直平行判定",
         "example": "建系后用坐标计算数量积"},
    ],
    "概率统计": [
        {"name": "分类列举", "when": "古典概型计数",
         "example": "枚举所有等可能基本事件"},
        {"name": "分布列三步", "when": "随机变量问题",
         "example": "确定取值→求概率→列分布列求期望"},
    ],
    "集合与逻辑": [
        {"name": "数轴/韦恩图", "when": "集合运算与含参",
         "example": "在数轴上画出区间求交并补"},
        {"name": "等价转化", "when": "充分必要条件判断",
         "example": "把条件 p、q 化为集合的包含关系"},
    ],
}


def get_methodologies() -> dict[str, list[dict[str, str]]]:
    """返回内置方法论模板。"""
    return {k: [dict(m) for m in v] for k, v in METHODOLOGIES.items()}


def seed_methodology(db: Database) -> int:
    """把方法论模板写入系统配置表，返回写入的分类数。"""
    count = 0
    for category, methods in METHODOLOGIES.items():
        reviews_crud.set_config(
            db, f"methodology:{category}", json.dumps(methods, ensure_ascii=False)
        )
        count += 1
    return count


def to_records() -> dict[str, Any]:
    """导出为可序列化记录（用于资源包/JSON）。"""
    return get_methodologies()
