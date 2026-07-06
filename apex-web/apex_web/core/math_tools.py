"""数学工具箱：解方程、求导、积分、化简、因式分解等。

基于 apex-math 模块的功能封装，提供统一的工具接口。
"""

from __future__ import annotations

from typing import Any


def solve_equation(equation: str, symbol: str | None = None) -> dict[str, Any]:
    """解方程。

    Args:
        equation: 方程字符串，如 "x^2 - 5x + 6 = 0"
        symbol: 求解变量，缺省自动检测

    Returns:
        包含解、步骤说明的字典
    """
    from apex_math.algebra import solve, factor, expand

    try:
        solutions = solve(equation, symbol)
        solutions_str = [str(s) for s in solutions]

        # 尝试因式分解
        factored = None
        try:
            if "=" in equation:
                left = equation.split("=", 1)[0].strip()
                factored = str(factor(left))
            else:
                factored = str(factor(equation))
        except Exception:
            pass

        return {
            "success": True,
            "solutions": solutions_str,
            "factored": factored,
            "steps": [
                f"原方程：{equation}",
                f"因式分解：{factored}" if factored else None,
                f"解得：x = {', '.join(solutions_str)}",
            ],
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "solutions": [],
        }


def simplify_expression(expr: str) -> dict[str, Any]:
    """化简表达式。"""
    from apex_math.algebra import simplify

    try:
        result = simplify(expr)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def factor_expression(expr: str) -> dict[str, Any]:
    """因式分解。"""
    from apex_math.algebra import factor

    try:
        result = factor(expr)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def expand_expression(expr: str) -> dict[str, Any]:
    """展开表达式。"""
    from apex_math.algebra import expand

    try:
        result = expand(expr)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def differentiate_expression(expr: str, var: str | None = None, order: int = 1) -> dict[str, Any]:
    """求导。"""
    from apex_math.calculus import differentiate

    try:
        result = differentiate(expr, var, order)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
            "order": order,
            "variable": var or "x",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def integrate_expression(expr: str, var: str | None = None,
                         lower: str | None = None, upper: str | None = None) -> dict[str, Any]:
    """积分（不定积分或定积分）。"""
    from apex_math.calculus import integrate

    try:
        result = integrate(expr, var, lower, upper)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
            "definite": lower is not None and upper is not None,
            "lower": lower,
            "upper": upper,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def compute_limit(expr: str, var: str, to: str, direction: str = "+") -> dict[str, Any]:
    """求极限。"""
    from apex_math.calculus import limit

    try:
        result = limit(expr, var, to, direction)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
            "variable": var,
            "approaches": to,
            "direction": direction,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def trig_simplify(expr: str) -> dict[str, Any]:
    """三角恒等变换化简。"""
    from apex_math.trigonometry import trig_simplify

    try:
        result = trig_simplify(expr)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def check_equivalence(expr1: str, expr2: str) -> dict[str, Any]:
    """验证两个表达式是否等价。"""
    from apex_math import are_equivalent, parse_expression

    try:
        e1 = parse_expression(expr1)
        e2 = parse_expression(expr2)
        equivalent = are_equivalent(e1, e2)
        return {
            "success": True,
            "equivalent": bool(equivalent),
            "expr1": expr1,
            "expr2": expr2,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def taylor_expand(expr: str, var: str = "x", around: str = "0", order: int = 6) -> dict[str, Any]:
    """泰勒级数展开。"""
    from apex_math.calculus import taylor_series

    try:
        result = taylor_series(expr, var, around, order)
        return {
            "success": True,
            "result": str(result),
            "original": expr,
            "variable": var,
            "around": around,
            "order": order,
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# 工具目录
TOOLS = {
    "solve": {
        "name": "解方程",
        "description": "解一元方程，支持多项式、三角、指数等",
        "icon": "📐",
        "params": [
            {"name": "equation", "label": "方程", "placeholder": "例如：x^2 - 5x + 6 = 0"},
            {"name": "symbol", "label": "变量（可选）", "placeholder": "默认自动检测"},
        ],
    },
    "simplify": {
        "name": "化简",
        "description": "化简数学表达式",
        "icon": "✨",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：(x^2-1)/(x-1)"},
        ],
    },
    "factor": {
        "name": "因式分解",
        "description": "对多项式进行因式分解",
        "icon": "🔍",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：x^2 - 1"},
        ],
    },
    "expand": {
        "name": "展开",
        "description": "展开乘积和幂",
        "icon": "📊",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：(x+1)^2"},
        ],
    },
    "differentiate": {
        "name": "求导",
        "description": "计算函数的导数",
        "icon": "📈",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：x^3 + 2x"},
            {"name": "var", "label": "变量（可选）", "placeholder": "默认 x"},
            {"name": "order", "label": "阶数", "placeholder": "默认 1"},
        ],
    },
    "integrate": {
        "name": "积分",
        "description": "计算不定积分或定积分",
        "icon": "∫",
        "params": [
            {"name": "expr", "label": "被积函数", "placeholder": "例如：2*x"},
            {"name": "var", "label": "变量（可选）", "placeholder": "默认 x"},
            {"name": "lower", "label": "下限（可选）", "placeholder": "定积分下限"},
            {"name": "upper", "label": "上限（可选）", "placeholder": "定积分上限"},
        ],
    },
    "limit": {
        "name": "极限",
        "description": "计算函数的极限",
        "icon": "∞",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：sin(x)/x"},
            {"name": "var", "label": "变量", "placeholder": "x"},
            {"name": "to", "label": "趋近值", "placeholder": "例如：0 或 oo"},
            {"name": "direction", "label": "方向", "placeholder": "+ 或 - 或 +-"},
        ],
    },
    "trig_simplify": {
        "name": "三角化简",
        "description": "利用三角恒等式化简",
        "icon": "🔺",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：sin(x)^2 + cos(x)^2"},
        ],
    },
    "equivalence": {
        "name": "等价验证",
        "description": "验证两个表达式是否等价",
        "icon": "✅",
        "params": [
            {"name": "expr1", "label": "表达式1", "placeholder": "例如：x^2 - 1"},
            {"name": "expr2", "label": "表达式2", "placeholder": "例如：(x-1)(x+1)"},
        ],
    },
    "taylor": {
        "name": "泰勒展开",
        "description": "函数的泰勒级数展开",
        "icon": "📐",
        "params": [
            {"name": "expr", "label": "表达式", "placeholder": "例如：sin(x)"},
            {"name": "var", "label": "变量", "placeholder": "默认 x"},
            {"name": "around", "label": "展开点", "placeholder": "默认 0"},
            {"name": "order", "label": "阶数", "placeholder": "默认 6"},
        ],
    },
}


def list_tools() -> dict[str, Any]:
    """列出所有可用工具。"""
    return {
        "tools": TOOLS,
        "categories": {
            "代数": ["solve", "simplify", "factor", "expand", "equivalence"],
            "微积分": ["differentiate", "integrate", "limit", "taylor"],
            "三角函数": ["trig_simplify"],
        },
    }
