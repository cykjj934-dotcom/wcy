"""Graphics (函数图像) API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter(tags=["graphics"])


@router.get("/graphics/presets")
def list_graphics_presets() -> dict[str, Any]:
    """列出预设图像。"""
    from apex_web.core.graphics import list_preset_plots
    return list_preset_plots()


@router.post("/graphics/plot-2d")
def plot_2d(params: dict[str, Any]) -> dict[str, Any]:
    """绘制2D函数图像。"""
    from apex_web.core.graphics import plot_function_2d

    try:
        expr = params.get("expression", "")
        x_min = float(params.get("x_min", -10))
        x_max = float(params.get("x_max", 10))
        title = params.get("title")
        return plot_function_2d(expr, x_min=x_min, x_max=x_max, title=title)
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/graphics/plot-2d-multiple")
def plot_2d_multiple(params: dict[str, Any]) -> dict[str, Any]:
    """绘制多个2D函数对比。"""
    from apex_web.core.graphics import plot_multiple_functions_2d

    try:
        expressions = params.get("expressions", [])
        x_min = float(params.get("x_min", -10))
        x_max = float(params.get("x_max", 10))
        labels = params.get("labels")
        return plot_multiple_functions_2d(expressions, x_min=x_min, x_max=x_max, labels=labels)
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/graphics/plot-parametric-2d")
def plot_parametric_2d(params: dict[str, Any]) -> dict[str, Any]:
    """绘制2D参数方程。"""
    from apex_web.core.graphics import plot_parametric_2d

    try:
        x_expr = params.get("x_expression", "")
        y_expr = params.get("y_expression", "")
        t_min = float(params.get("t_min", 0))
        t_max = float(params.get("t_max", 6.28))
        title = params.get("title")
        return plot_parametric_2d(x_expr, y_expr, t_min=t_min, t_max=t_max, title=title)
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/graphics/plot-3d")
def plot_3d(params: dict[str, Any]) -> dict[str, Any]:
    """绘制3D曲面。"""
    from apex_web.core.graphics import plot_surface_3d

    try:
        expr = params.get("expression", "")
        x_min = float(params.get("x_min", -5))
        x_max = float(params.get("x_max", 5))
        y_min = float(params.get("y_min", -5))
        y_max = float(params.get("y_max", 5))
        title = params.get("title")
        cmap = params.get("cmap", "viridis")
        return plot_surface_3d(
            expr, x_min=x_min, x_max=x_max, y_min=y_min, y_max=y_max,
            title=title, cmap=cmap,
        )
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/graphics/plot-3d-parametric")
def plot_3d_parametric(params: dict[str, Any]) -> dict[str, Any]:
    """绘制3D参数曲面。"""
    from apex_web.core.graphics import plot_parametric_surface_3d

    try:
        x_expr = params.get("x_expression", "")
        y_expr = params.get("y_expression", "")
        z_expr = params.get("z_expression", "")
        u_min = float(params.get("u_min", 0))
        u_max = float(params.get("u_max", 6.28))
        v_min = float(params.get("v_min", 0))
        v_max = float(params.get("v_max", 3.14))
        title = params.get("title")
        return plot_parametric_surface_3d(
            x_expr, y_expr, z_expr,
            u_min=u_min, u_max=u_max, v_min=v_min, v_max=v_max,
            title=title,
        )
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/graphics/plot-contour")
def plot_contour(params: dict[str, Any]) -> dict[str, Any]:
    """绘制等高线图。"""
    from apex_web.core.graphics import plot_contour

    try:
        expr = params.get("expression", "")
        x_min = float(params.get("x_min", -5))
        x_max = float(params.get("x_max", 5))
        y_min = float(params.get("y_min", -5))
        y_max = float(params.get("y_max", 5))
        title = params.get("title")
        filled = params.get("filled", True)
        return plot_contour(
            expr, x_min=x_min, x_max=x_max, y_min=y_min, y_max=y_max,
            title=title, filled=filled,
        )
    except Exception as e:
        return {"success": False, "error": str(e)}
