"""Math Tools and Graphing Tools APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter(tags=["math-tools", "graph-tools"])


# ── Math Tools ────────────────────────────────────────────────────
@router.get("/math-tools/")
def list_math_tools() -> dict[str, Any]:
    """列出所有数学工具。"""
    from apex_web.core.math_tools import list_tools
    return list_tools()


@router.post("/math-tools/{tool_name}")
def run_math_tool(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    """运行指定的数学工具。"""
    from apex_web.core.math_tools import (
        solve_equation, simplify_expression, factor_expression, expand_expression,
        differentiate_expression, integrate_expression, compute_limit,
        trig_simplify, check_equivalence, taylor_expand,
    )

    tool_map = {
        "solve": solve_equation,
        "simplify": simplify_expression,
        "factor": factor_expression,
        "expand": expand_expression,
        "differentiate": differentiate_expression,
        "integrate": integrate_expression,
        "limit": compute_limit,
        "trig_simplify": trig_simplify,
        "equivalence": check_equivalence,
        "taylor": taylor_expand,
    }

    if tool_name not in tool_map:
        return {"success": False, "error": f"未知工具：{tool_name}"}

    try:
        clean_params = {k: v for k, v in params.items() if v is not None and str(v).strip() != ""}
        result = tool_map[tool_name](**clean_params)
        return result
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Graphing Tools ────────────────────────────────────────────────
@router.get("/graph-tools/")
def list_graph_tools() -> dict[str, Any]:
    """列出所有图像工具。"""
    from apex_web.core.graphing import list_graph_tools
    return list_graph_tools()


@router.post("/graph-tools/{tool_name}")
def run_graph_tool(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    """运行指定的图像工具。"""
    from apex_web.core.graphing import (
        plot_2d_function, plot_2d_functions, plot_3d_surface,
        plot_derivative, plot_integral,
    )

    def _float_or_none(v):
        if v is None or str(v).strip() == "":
            return None
        try:
            return float(v)
        except (ValueError, TypeError):
            return None

    def _int_or_none(v):
        if v is None or str(v).strip() == "":
            return None
        try:
            return int(v)
        except (ValueError, TypeError):
            return None

    try:
        clean_params = {k: v for k, v in params.items() if v is not None and str(v).strip() != ""}

        if tool_name == "2d-single":
            return plot_2d_function(
                expr=clean_params.get("expr", ""),
                x_min=_float_or_none(clean_params.get("x_min")) or -10,
                x_max=_float_or_none(clean_params.get("x_max")) or 10,
            )
        elif tool_name == "2d-compare":
            exprs_str = clean_params.get("expressions", "")
            expressions = [e.strip() for e in exprs_str.split(",") if e.strip()]
            return plot_2d_functions(
                expressions=expressions,
                x_min=_float_or_none(clean_params.get("x_min")) or -10,
                x_max=_float_or_none(clean_params.get("x_max")) or 10,
            )
        elif tool_name == "3d-surface":
            return plot_3d_surface(
                expr=clean_params.get("expr", ""),
                x_min=_float_or_none(clean_params.get("x_min")) or -5,
                x_max=_float_or_none(clean_params.get("x_max")) or 5,
                y_min=_float_or_none(clean_params.get("y_min")) or -5,
                y_max=_float_or_none(clean_params.get("y_max")) or 5,
            )
        elif tool_name == "derivative":
            return plot_derivative(
                expr=clean_params.get("expr", ""),
                order=_int_or_none(clean_params.get("order")) or 1,
                x_min=_float_or_none(clean_params.get("x_min")) or -10,
                x_max=_float_or_none(clean_params.get("x_max")) or 10,
            )
        elif tool_name == "integral":
            return plot_integral(
                expr=clean_params.get("expr", ""),
                a=_float_or_none(clean_params.get("a")) or 0,
                b=_float_or_none(clean_params.get("b")) or 5,
            )
        else:
            return {"success": False, "error": f"未知工具：{tool_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}
