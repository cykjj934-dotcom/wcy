"""几何计算模块 - 支持平面几何、立体几何、解析几何计算。

基于 sympy 和自定义算法，提供：
- 平面几何：距离、面积、周长、角度
- 解析几何：直线、圆、椭圆、双曲线、抛物线
- 立体几何：体积、表面积、空间距离
"""

from __future__ import annotations

import math
from typing import Any


# ═══════════════════════════════════════════════════════════════════
# 平面几何
# ═══════════════════════════════════════════════════════════════════

def distance_2d(x1: float, y1: float, x2: float, y2: float) -> dict[str, Any]:
    """计算两点之间的距离。"""
    dist = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
    return {
        "success": True,
        "distance": dist,
        "formula": "√[(x₂-x₁)² + (y₂-y₁)²]",
        "steps": [
            f"两点坐标：({x1}, {y1}) 和 ({x2}, {y2})",
            f"距离 = √[({x2}-{x1})² + ({y2}-{y1})²]",
            f"     = √[{(x2-x1)**2} + {(y2-y1)**2}]",
            f"     = √{(x2-x1)**2 + (y2-y1)**2}",
            f"     = {dist:.4f}",
        ],
    }


def triangle_area(a: float, b: float, c: float) -> dict[str, Any]:
    """已知三边求三角形面积（海伦公式）。"""
    if a + b <= c or a + c <= b or b + c <= a:
        return {"success": False, "error": "三边不能构成三角形"}

    s = (a + b + c) / 2
    area = math.sqrt(s * (s - a) * (s - b) * (s - c))

    return {
        "success": True,
        "area": area,
        "perimeter": a + b + c,
        "semi_perimeter": s,
        "formula": "S = √[s(s-a)(s-b)(s-c)]，其中 s = (a+b+c)/2",
        "steps": [
            f"三边长：a={a}, b={b}, c={c}",
            f"半周长 s = ({a}+{b}+{c})/2 = {s}",
            f"面积 S = √[{s}×({s}-{a})×({s}-{b})×({s}-{c})]",
            f"     = √[{s}×{s-a}×{s-b}×{s-c}]",
            f"     = √{s*(s-a)*(s-b)*(s-c):.4f}",
            f"     = {area:.4f}",
        ],
    }


def triangle_area_heron(x1: float, y1: float, x2: float, y2: float, x3: float, y3: float) -> dict[str, Any]:
    """已知三点坐标求三角形面积（行列式法）。"""
    area = 0.5 * abs(x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))

    # 计算三边长度
    a = math.sqrt((x2 - x3) ** 2 + (y2 - y3) ** 2)
    b = math.sqrt((x1 - x3) ** 2 + (y1 - y3) ** 2)
    c = math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)

    return {
        "success": True,
        "area": area,
        "sides": {"a": a, "b": b, "c": c},
        "perimeter": a + b + c,
        "formula": "S = ½|x₁(y₂-y₃) + x₂(y₃-y₁) + x₃(y₁-y₂)|",
        "steps": [
            f"三点坐标：A({x1},{y1}), B({x2},{y2}), C({x3},{y3})",
            f"面积 S = ½|{x1}×({y2}-{y3}) + {x2}×({y3}-{y1}) + {x3}×({y1}-{y2})|",
            f"     = ½|{x1*(y2-y3)} + {x2*(y3-y1)} + {x3*(y1-y2)}|",
            f"     = ½|{x1*(y2-y3) + x2*(y3-y1) + x3*(y1-y2)}|",
            f"     = {area}",
        ],
    }


def circle_area(r: float) -> dict[str, Any]:
    """圆的面积和周长。"""
    area = math.pi * r * r
    circumference = 2 * math.pi * r
    return {
        "success": True,
        "area": area,
        "circumference": circumference,
        "radius": r,
        "diameter": 2 * r,
        "formulas": ["S = πr²", "C = 2πr"],
    }


def sector_area(r: float, angle_deg: float) -> dict[str, Any]:
    """扇形面积。"""
    angle_rad = math.radians(angle_deg)
    area = 0.5 * r * r * angle_rad
    arc_length = r * angle_rad

    return {
        "success": True,
        "area": area,
        "arc_length": arc_length,
        "radius": r,
        "angle_deg": angle_deg,
        "angle_rad": angle_rad,
        "formula": "S = ½r²θ = (θ/360°) × πr²",
    }


# ═══════════════════════════════════════════════════════════════════
# 解析几何
# ═══════════════════════════════════════════════════════════════════

def line_equation(x1: float, y1: float, x2: float, y2: float) -> dict[str, Any]:
    """求过两点的直线方程。"""
    dx = x2 - x1
    dy = y2 - y1

    if dx == 0 and dy == 0:
        return {"success": False, "error": "两点重合，不能确定直线"}

    if dx == 0:
        return {
            "success": True,
            "type": "vertical",
            "equation": f"x = {x1}",
            "slope": None,
            "x_intercept": x1,
            "y_intercept": None,
            "steps": [f"两点横坐标相同，直线为垂直于x轴的直线：x = {x1}"],
        }

    slope = dy / dx
    intercept = y1 - slope * x1

    equation = f"y = {slope:.4f}x"
    if intercept >= 0:
        equation += f" + {intercept:.4f}"
    else:
        equation += f" - {abs(intercept):.4f}"

    # 一般式 Ax + By + C = 0
    A = dy
    B = -dx
    C = dx * y1 - dy * x1

    return {
        "success": True,
        "type": "slope_intercept",
        "equation": equation,
        "general_form": f"{A}x + {B}y + {C} = 0",
        "slope": slope,
        "x_intercept": -C / A if A != 0 else None,
        "y_intercept": intercept,
        "steps": [
            f"两点：({x1}, {y1}) 和 ({x2}, {y2})",
            f"斜率 k = ({y2}-{y1})/({x2}-{x1}) = {slope:.4f}",
            f"截距 b = {y1} - {slope:.4f}×{x1} = {intercept:.4f}",
            f"直线方程：{equation}",
        ],
    }


def line_intersection(
    a1: float, b1: float, c1: float,
    a2: float, b2: float, c2: float,
) -> dict[str, Any]:
    """求两条直线的交点（一般式：Ax + By + C = 0）。"""
    det = a1 * b2 - a2 * b1

    if abs(det) < 1e-10:
        # 检查是否重合
        if abs(a1 * c2 - a2 * c1) < 1e-10 and abs(b1 * c2 - b2 * c1) < 1e-10:
            return {"success": True, "type": "coincident", "message": "两条直线重合"}
        else:
            return {"success": True, "type": "parallel", "message": "两条直线平行，无交点"}

    x = (b1 * c2 - b2 * c1) / det
    y = (a2 * c1 - a1 * c2) / det

    return {
        "success": True,
        "type": "intersecting",
        "intersection": {"x": x, "y": y},
        "steps": [
            f"直线1：{a1}x + {b1}y + {c1} = 0",
            f"直线2：{a2}x + {b2}y + {c2} = 0",
            f"系数行列式 D = {a1}×{b2} - {a2}×{b1} = {det}",
            f"x = (b₁c₂ - b₂c₁) / D = ({b1}×{c2} - {b2}×{c1}) / {det} = {x}",
            f"y = (a₂c₁ - a₁c₂) / D = ({a2}×{c1} - {a1}×{c2}) / {det} = {y}",
            f"交点：({x:.4f}, {y:.4f})",
        ],
    }


def circle_equation(h: float, k: float, r: float) -> dict[str, Any]:
    """圆的标准方程和一般方程。"""
    # 标准方程：(x - h)² + (y - k)² = r²
    # 一般方程：x² + y² + Dx + Ey + F = 0
    D = -2 * h
    E = -2 * k
    F = h * h + k * k - r * r

    return {
        "success": True,
        "center": {"x": h, "y": k},
        "radius": r,
        "standard_form": f"(x - {h})² + (y - {k})² = {r}²",
        "general_form": f"x² + y² + {D}x + {E}y + {F} = 0",
        "area": math.pi * r * r,
        "circumference": 2 * math.pi * r,
    }


# ═══════════════════════════════════════════════════════════════════
# 立体几何
# ═══════════════════════════════════════════════════════════════════

def distance_3d(x1: float, y1: float, z1: float, x2: float, y2: float, z2: float) -> dict[str, Any]:
    """空间两点距离。"""
    dist = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
    return {
        "success": True,
        "distance": dist,
        "formula": "√[(x₂-x₁)² + (y₂-y₁)² + (z₂-z₁)²]",
        "steps": [
            f"空间两点：({x1}, {y1}, {z1}) 和 ({x2}, {y2}, {z2})",
            f"距离 = √[({x2}-{x1})² + ({y2}-{y1})² + ({z2}-{z1})²]",
            f"     = √{(x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2}",
            f"     = {dist:.4f}",
        ],
    }


def cube_volume(a: float) -> dict[str, Any]:
    """正方体体积和表面积。"""
    volume = a ** 3
    surface_area = 6 * a * a
    return {
        "success": True,
        "volume": volume,
        "surface_area": surface_area,
        "side": a,
        "space_diagonal": a * math.sqrt(3),
        "formulas": ["V = a³", "S = 6a²", "体对角线 = a√3"],
    }


def cuboid_volume(a: float, b: float, c: float) -> dict[str, Any]:
    """长方体体积和表面积。"""
    volume = a * b * c
    surface_area = 2 * (a * b + b * c + a * c)
    space_diagonal = math.sqrt(a * a + b * b + c * c)
    return {
        "success": True,
        "volume": volume,
        "surface_area": surface_area,
        "space_diagonal": space_diagonal,
        "formulas": ["V = abc", "S = 2(ab + bc + ac)", "体对角线 = √(a²+b²+c²)"],
    }


def sphere_volume(r: float) -> dict[str, Any]:
    """球的体积和表面积。"""
    volume = (4 / 3) * math.pi * r ** 3
    surface_area = 4 * math.pi * r * r
    return {
        "success": True,
        "volume": volume,
        "surface_area": surface_area,
        "radius": r,
        "diameter": 2 * r,
        "formulas": ["V = (4/3)πr³", "S = 4πr²"],
    }


def cylinder_volume(r: float, h: float) -> dict[str, Any]:
    """圆柱体积和表面积。"""
    volume = math.pi * r * r * h
    lateral_area = 2 * math.pi * r * h
    surface_area = lateral_area + 2 * math.pi * r * r
    return {
        "success": True,
        "volume": volume,
        "lateral_area": lateral_area,
        "surface_area": surface_area,
        "radius": r,
        "height": h,
        "formulas": ["V = πr²h", "侧面积 = 2πrh", "表面积 = 2πr(h + r)"],
    }


def cone_volume(r: float, h: float) -> dict[str, Any]:
    """圆锥体积和表面积。"""
    volume = (1 / 3) * math.pi * r * r * h
    slant_height = math.sqrt(r * r + h * h)
    lateral_area = math.pi * r * slant_height
    surface_area = lateral_area + math.pi * r * r
    return {
        "success": True,
        "volume": volume,
        "lateral_area": lateral_area,
        "surface_area": surface_area,
        "slant_height": slant_height,
        "radius": r,
        "height": h,
        "formulas": ["V = (1/3)πr²h", "母线 l = √(r²+h²)", "侧面积 = πrl"],
    }


def pyramid_volume(base_area: float, h: float) -> dict[str, Any]:
    """棱锥体积。"""
    volume = (1 / 3) * base_area * h
    return {
        "success": True,
        "volume": volume,
        "base_area": base_area,
        "height": h,
        "formula": "V = (1/3) × 底面积 × 高",
    }


# ═══════════════════════════════════════════════════════════════════
# 工具目录
# ═══════════════════════════════════════════════════════════════════

GEOMETRY_TOOLS = {
    "distance-2d": {
        "name": "两点距离（平面）",
        "description": "计算平面直角坐标系中两点之间的距离",
        "icon": "📏",
        "category": "平面几何",
        "params": [
            {"name": "x1", "label": "点1 x坐标", "placeholder": "例如：0"},
            {"name": "y1", "label": "点1 y坐标", "placeholder": "例如：0"},
            {"name": "x2", "label": "点2 x坐标", "placeholder": "例如：3"},
            {"name": "y2", "label": "点2 y坐标", "placeholder": "例如：4"},
        ],
    },
    "triangle-area": {
        "name": "三角形面积（三边）",
        "description": "用海伦公式计算三角形面积",
        "icon": "🔺",
        "category": "平面几何",
        "params": [
            {"name": "a", "label": "边长 a", "placeholder": "例如：3"},
            {"name": "b", "label": "边长 b", "placeholder": "例如：4"},
            {"name": "c", "label": "边长 c", "placeholder": "例如：5"},
        ],
    },
    "triangle-area-3points": {
        "name": "三角形面积（三点）",
        "description": "已知三点坐标求三角形面积",
        "icon": "📐",
        "category": "平面几何",
        "params": [
            {"name": "x1", "label": "点A x", "placeholder": "0"},
            {"name": "y1", "label": "点A y", "placeholder": "0"},
            {"name": "x2", "label": "点B x", "placeholder": "3"},
            {"name": "y2", "label": "点B y", "placeholder": "0"},
            {"name": "x3", "label": "点C x", "placeholder": "0"},
            {"name": "y3", "label": "点C y", "placeholder": "4"},
        ],
    },
    "circle": {
        "name": "圆的面积和周长",
        "description": "计算圆的面积、周长、直径",
        "icon": "⭕",
        "category": "平面几何",
        "params": [
            {"name": "r", "label": "半径 r", "placeholder": "例如：5"},
        ],
    },
    "sector": {
        "name": "扇形面积",
        "description": "计算扇形面积和弧长",
        "icon": "🥧",
        "category": "平面几何",
        "params": [
            {"name": "r", "label": "半径 r", "placeholder": "例如：5"},
            {"name": "angle_deg", "label": "圆心角（度）", "placeholder": "例如：60"},
        ],
    },
    "line-equation": {
        "name": "直线方程",
        "description": "求过两点的直线方程",
        "icon": "📈",
        "category": "解析几何",
        "params": [
            {"name": "x1", "label": "点1 x", "placeholder": "0"},
            {"name": "y1", "label": "点1 y", "placeholder": "1"},
            {"name": "x2", "label": "点2 x", "placeholder": "1"},
            {"name": "y2", "label": "点2 y", "placeholder": "2"},
        ],
    },
    "line-intersection": {
        "name": "两直线交点",
        "description": "求两条直线的交点坐标",
        "icon": "✖️",
        "category": "解析几何",
        "params": [
            {"name": "a1", "label": "直线1 A", "placeholder": "1"},
            {"name": "b1", "label": "直线1 B", "placeholder": "1"},
            {"name": "c1", "label": "直线1 C", "placeholder": "-1"},
            {"name": "a2", "label": "直线2 A", "placeholder": "1"},
            {"name": "b2", "label": "直线2 B", "placeholder": "-1"},
            {"name": "c2", "label": "直线2 C", "placeholder": "0"},
        ],
    },
    "distance-3d": {
        "name": "空间两点距离",
        "description": "计算空间直角坐标系中两点之间的距离",
        "icon": "📐",
        "category": "立体几何",
        "params": [
            {"name": "x1", "label": "点1 x", "placeholder": "0"},
            {"name": "y1", "label": "点1 y", "placeholder": "0"},
            {"name": "z1", "label": "点1 z", "placeholder": "0"},
            {"name": "x2", "label": "点2 x", "placeholder": "1"},
            {"name": "y2", "label": "点2 y", "placeholder": "2"},
            {"name": "z2", "label": "点2 z", "placeholder": "3"},
        ],
    },
    "cube": {
        "name": "正方体",
        "description": "正方体体积、表面积、体对角线",
        "icon": "🧊",
        "category": "立体几何",
        "params": [
            {"name": "a", "label": "棱长 a", "placeholder": "例如：5"},
        ],
    },
    "cuboid": {
        "name": "长方体",
        "description": "长方体体积、表面积、体对角线",
        "icon": "📦",
        "category": "立体几何",
        "params": [
            {"name": "a", "label": "长 a", "placeholder": "例如：3"},
            {"name": "b", "label": "宽 b", "placeholder": "例如：4"},
            {"name": "c", "label": "高 c", "placeholder": "例如：5"},
        ],
    },
    "sphere": {
        "name": "球",
        "description": "球的体积和表面积",
        "icon": "🌐",
        "category": "立体几何",
        "params": [
            {"name": "r", "label": "半径 r", "placeholder": "例如：5"},
        ],
    },
    "cylinder": {
        "name": "圆柱",
        "description": "圆柱体积和表面积",
        "icon": "🥫",
        "category": "立体几何",
        "params": [
            {"name": "r", "label": "底面半径 r", "placeholder": "例如：3"},
            {"name": "h", "label": "高 h", "placeholder": "例如：5"},
        ],
    },
    "cone": {
        "name": "圆锥",
        "description": "圆锥体积和表面积",
        "icon": "🔺",
        "category": "立体几何",
        "params": [
            {"name": "r", "label": "底面半径 r", "placeholder": "例如：3"},
            {"name": "h", "label": "高 h", "placeholder": "例如：4"},
        ],
    },
}


# ── 工具分发（供 /api/geometry/{tool_name} 路由使用）
_GEO_DISPATCH = {
    "distance-2d": distance_2d,
    "triangle-area": triangle_area,
    "triangle-area-3points": triangle_area_heron,
    "circle": circle_area,
    "sector": sector_area,
    "line-equation": line_equation,
    "line-intersection": line_intersection,
    "distance-3d": distance_3d,
    "cube": cube_volume,
    "cuboid": cuboid_volume,
    "sphere": sphere_volume,
    "cylinder": cylinder_volume,
    "cone": cone_volume,
}


def calculate_geometry(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    """统一几何工具分发入口。"""
    fn = _GEO_DISPATCH.get(tool_name)
    if fn is None:
        return {"success": False, "error": f"未知工具：{tool_name}"}
    # 过滤空值参数并转换类型
    def _float(v, default=None):
        if v is None or str(v).strip() == "":
            return default
        try:
            return float(v)
        except (ValueError, TypeError):
            return default
    clean = {k: v for k, v in params.items() if v is not None and str(v).strip() != ""}
    # 从工具定义中读取参数类型并转换
    tool_def = GEOMETRY_TOOLS.get(tool_name, {})
    param_defs = tool_def.get("params", [])
    kwargs = {}
    for p in param_defs:
        name = p["name"]
        if name in clean:
            kwargs[name] = _float(clean[name], 0)
        else:
            kwargs[name] = 0  # 缺失参数给默认 0
    return fn(**kwargs)


def list_geometry_tools() -> dict[str, Any]:
    """列出所有几何工具。"""
    categories = {}
    for tool_id, tool in GEOMETRY_TOOLS.items():
        cat = tool.get("category", "其他")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(tool_id)

    return {
        "tools": GEOMETRY_TOOLS,
        "categories": categories,
    }
