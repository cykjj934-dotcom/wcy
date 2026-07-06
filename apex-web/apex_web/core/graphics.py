"""数学图形渲染模块。

基于 matplotlib + SymPy + NumPy，支持：
- 2D 函数图像（显式函数、参数方程、隐函数）
- 3D 函数图像（曲面、参数曲面）
- 多函数对比
- 自动保存为图片
"""

from __future__ import annotations

import base64
import io
import os
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import numpy as np
from sympy import sympify, Symbol, lambdify

# 设置中文字体
plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


def _setup_mpl_config():
    """设置matplotlib配置目录，避免权限问题。"""
    # 使用项目内的缓存目录
    project_dir = Path.cwd()
    if (project_dir / "apex-main").exists() or (project_dir / "apex-math").exists():
        cache_dir = project_dir / ".apex-data" / "mpl-cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
        os.environ['MPLCONFIGDIR'] = str(cache_dir)


_setup_mpl_config()


def plot_function_2d(
    expr_str: str,
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制2D显式函数图像。

    Args:
        expr_str: 函数表达式，如 "sin(x)", "x^2 - 2*x + 1"
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        grid: 是否显示网格
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        x = Symbol('x')
        expr = sympify(expr_str)
        f = lambdify(x, expr, 'numpy')

        x_vals = np.linspace(x_min, x_max, num_points)
        y_vals = f(x_vals)

        fig, ax = plt.subplots(figsize=figsize)
        ax.plot(x_vals, y_vals, linewidth=2, color='#3b8dd8')

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'y = {expr_str}', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)

        if grid:
            ax.grid(True, alpha=0.3, linestyle='--')

        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color='black', linewidth=0.8, alpha=0.5)

        plt.tight_layout()

        # 保存为base64
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "expression": expr_str,
            "x_range": [x_min, x_max],
            "type": "2d_function",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def plot_multiple_functions_2d(
    expressions: list[str],
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    labels: list[str] | None = None,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制多个2D函数对比图像。

    Args:
        expressions: 函数表达式列表
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        labels: 每个函数的标签
        grid: 是否显示网格
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        colors = ['#3b8dd8', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6', '#1abc9c']

        fig, ax = plt.subplots(figsize=figsize)
        x = Symbol('x')
        x_vals = np.linspace(x_min, x_max, num_points)

        for i, expr_str in enumerate(expressions):
            expr = sympify(expr_str)
            f = lambdify(x, expr, 'numpy')
            y_vals = f(x_vals)

            label = labels[i] if labels and i < len(labels) else f'y = {expr_str}'
            ax.plot(x_vals, y_vals, linewidth=2, color=colors[i % len(colors)], label=label)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title('函数对比', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        ax.legend(fontsize=10)

        if grid:
            ax.grid(True, alpha=0.3, linestyle='--')

        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color='black', linewidth=0.8, alpha=0.5)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "expressions": expressions,
            "x_range": [x_min, x_max],
            "type": "2d_multiple",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def plot_parametric_2d(
    x_expr_str: str,
    y_expr_str: str,
    t_min: float = 0,
    t_max: float = 2 * np.pi,
    param: str = 't',
    num_points: int = 1000,
    title: str | None = None,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制2D参数方程图像。

    Args:
        x_expr_str: x关于参数的表达式
        y_expr_str: y关于参数的表达式
        t_min: 参数最小值
        t_max: 参数最大值
        param: 参数名
        num_points: 采样点数
        title: 图表标题
        grid: 是否显示网格
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        t = Symbol(param)
        x_expr = sympify(x_expr_str)
        y_expr = sympify(y_expr_str)

        f_x = lambdify(t, x_expr, 'numpy')
        f_y = lambdify(t, y_expr, 'numpy')

        t_vals = np.linspace(t_min, t_max, num_points)
        x_vals = f_x(t_vals)
        y_vals = f_y(t_vals)

        fig, ax = plt.subplots(figsize=figsize)
        ax.plot(x_vals, y_vals, linewidth=2, color='#e74c3c')

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'参数方程: x={x_expr_str}, y={y_expr_str}', fontsize=12, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)

        if grid:
            ax.grid(True, alpha=0.3, linestyle='--')

        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color='black', linewidth=0.8, alpha=0.5)
        ax.set_aspect('equal', adjustable='box')

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "x_expression": x_expr_str,
            "y_expression": y_expr_str,
            "param_range": [t_min, t_max],
            "type": "2d_parametric",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def plot_surface_3d(
    expr_str: str,
    x_min: float = -5,
    x_max: float = 5,
    y_min: float = -5,
    y_max: float = 5,
    num_points: int = 100,
    title: str | None = None,
    cmap: str = 'viridis',
    figsize: tuple[int, int] = (10, 8),
) -> dict[str, Any]:
    """绘制3D曲面图像。

    Args:
        expr_str: z关于x,y的表达式，如 "sin(sqrt(x^2+y^2))"
        x_min, x_max: x轴范围
        y_min, y_max: y轴范围
        num_points: 每个方向的采样点数
        title: 图表标题
        cmap: 颜色映射
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        x, y = Symbol('x'), Symbol('y')
        expr = sympify(expr_str)
        f = lambdify((x, y), expr, 'numpy')

        x_vals = np.linspace(x_min, x_max, num_points)
        y_vals = np.linspace(y_min, y_max, num_points)
        X, Y = np.meshgrid(x_vals, y_vals)
        Z = f(X, Y)

        fig = plt.figure(figsize=figsize)
        ax = fig.add_subplot(111, projection='3d')

        surf = ax.plot_surface(X, Y, Z, cmap=cmap, linewidth=0, antialiased=True, alpha=0.9)
        fig.colorbar(surf, ax=ax, shrink=0.5, aspect=10)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'z = {expr_str}', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=10)
        ax.set_ylabel('y', fontsize=10)
        ax.set_zlabel('z', fontsize=10)

        # 调整视角
        ax.view_init(elev=30, azim=45)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "expression": expr_str,
            "x_range": [x_min, x_max],
            "y_range": [y_min, y_max],
            "type": "3d_surface",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def plot_parametric_surface_3d(
    x_expr_str: str,
    y_expr_str: str,
    z_expr_str: str,
    u_min: float = 0,
    u_max: float = 2 * np.pi,
    v_min: float = 0,
    v_max: float = np.pi,
    num_points: int = 50,
    title: str | None = None,
    cmap: str = 'viridis',
    figsize: tuple[int, int] = (10, 8),
) -> dict[str, Any]:
    """绘制3D参数曲面图像。

    Args:
        x_expr_str: x关于u,v的表达式
        y_expr_str: y关于u,v的表达式
        z_expr_str: z关于u,v的表达式
        u_min, u_max: 参数u的范围
        v_min, v_max: 参数v的范围
        num_points: 每个方向的采样点数
        title: 图表标题
        cmap: 颜色映射
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        from sympy import symbols
        u, v = symbols('u v')

        x_expr = sympify(x_expr_str)
        y_expr = sympify(y_expr_str)
        z_expr = sympify(z_expr_str)

        f_x = lambdify((u, v), x_expr, 'numpy')
        f_y = lambdify((u, v), y_expr, 'numpy')
        f_z = lambdify((u, v), z_expr, 'numpy')

        u_vals = np.linspace(u_min, u_max, num_points)
        v_vals = np.linspace(v_min, v_max, num_points)
        U, V = np.meshgrid(u_vals, v_vals)

        X = f_x(U, V)
        Y = f_y(U, V)
        Z = f_z(U, V)

        fig = plt.figure(figsize=figsize)
        ax = fig.add_subplot(111, projection='3d')

        surf = ax.plot_surface(X, Y, Z, cmap=cmap, linewidth=0, antialiased=True, alpha=0.9)
        fig.colorbar(surf, ax=ax, shrink=0.5, aspect=10)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title('参数曲面', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=10)
        ax.set_ylabel('y', fontsize=10)
        ax.set_zlabel('z', fontsize=10)
        ax.view_init(elev=30, azim=45)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "x_expression": x_expr_str,
            "y_expression": y_expr_str,
            "z_expression": z_expr_str,
            "type": "3d_parametric",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def plot_contour(
    expr_str: str,
    x_min: float = -5,
    x_max: float = 5,
    y_min: float = -5,
    y_max: float = 5,
    num_points: int = 100,
    title: str | None = None,
    cmap: str = 'viridis',
    filled: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制等高线图。

    Args:
        expr_str: z关于x,y的表达式
        x_min, x_max: x轴范围
        y_min, y_max: y轴范围
        num_points: 每个方向的采样点数
        title: 图表标题
        cmap: 颜色映射
        filled: 是否填充
        figsize: 图片尺寸

    Returns:
        包含base64图片和信息的字典
    """
    try:
        x, y = Symbol('x'), Symbol('y')
        expr = sympify(expr_str)
        f = lambdify((x, y), expr, 'numpy')

        x_vals = np.linspace(x_min, x_max, num_points)
        y_vals = np.linspace(y_min, y_max, num_points)
        X, Y = np.meshgrid(x_vals, y_vals)
        Z = f(X, Y)

        fig, ax = plt.subplots(figsize=figsize)

        if filled:
            contour = ax.contourf(X, Y, Z, cmap=cmap, levels=20)
            fig.colorbar(contour, ax=ax)
            ax.contour(X, Y, Z, colors='black', linewidths=0.5, levels=10)
        else:
            contour = ax.contour(X, Y, Z, cmap=cmap, levels=20)
            fig.colorbar(contour, ax=ax)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'等高线: z = {expr_str}', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        ax.grid(True, alpha=0.3, linestyle='--')

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_base64,
            "image_type": "base64",
            "expression": expr_str,
            "type": "contour",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


# 预设的经典图像
PRESET_PLOTS = {
    "sin": {
        "name": "正弦函数",
        "expression": "sin(x)",
        "x_min": -2 * np.pi,
        "x_max": 2 * np.pi,
        "category": "三角函数",
    },
    "cos": {
        "name": "余弦函数",
        "expression": "cos(x)",
        "x_min": -2 * np.pi,
        "x_max": 2 * np.pi,
        "category": "三角函数",
    },
    "tan": {
        "name": "正切函数",
        "expression": "tan(x)",
        "x_min": -np.pi / 2 + 0.1,
        "x_max": np.pi / 2 - 0.1,
        "category": "三角函数",
    },
    "parabola": {
        "name": "抛物线",
        "expression": "x**2",
        "x_min": -5,
        "x_max": 5,
        "category": "二次函数",
    },
    "cubic": {
        "name": "三次函数",
        "expression": "x**3",
        "x_min": -3,
        "x_max": 3,
        "category": "多项式",
    },
    "exponential": {
        "name": "指数函数",
        "expression": "exp(x)",
        "x_min": -3,
        "x_max": 3,
        "category": "指数对数",
    },
    "log": {
        "name": "对数函数",
        "expression": "log(x)",
        "x_min": 0.1,
        "x_max": 5,
        "category": "指数对数",
    },
    "circle": {
        "name": "单位圆（参数方程）",
        "type": "parametric",
        "x_expression": "cos(t)",
        "y_expression": "sin(t)",
        "t_min": 0,
        "t_max": 2 * np.pi,
        "category": "参数方程",
    },
    "ellipse": {
        "name": "椭圆（参数方程）",
        "type": "parametric",
        "x_expression": "3*cos(t)",
        "y_expression": "2*sin(t)",
        "t_min": 0,
        "t_max": 2 * np.pi,
        "category": "参数方程",
    },
    "saddle": {
        "name": "马鞍面",
        "type": "3d",
        "expression": "x**2 - y**2",
        "x_min": -3,
        "x_max": 3,
        "y_min": -3,
        "y_max": 3,
        "category": "3D曲面",
    },
    "paraboloid": {
        "name": "旋转抛物面",
        "type": "3d",
        "expression": "x**2 + y**2",
        "x_min": -3,
        "x_max": 3,
        "y_min": -3,
        "y_max": 3,
        "category": "3D曲面",
    },
    "wave": {
        "name": "波浪曲面",
        "type": "3d",
        "expression": "sin(sqrt(x**2 + y**2))",
        "x_min": -5,
        "x_max": 5,
        "y_min": -5,
        "y_max": 5,
        "category": "3D曲面",
    },
    "sphere": {
        "name": "球面（参数曲面）",
        "type": "3d_parametric",
        "x_expression": "sin(v)*cos(u)",
        "y_expression": "sin(v)*sin(u)",
        "z_expression": "cos(v)",
        "u_min": 0,
        "u_max": 2 * np.pi,
        "v_min": 0,
        "v_max": np.pi,
        "category": "3D参数曲面",
    },
    "torus": {
        "name": "环面（参数曲面）",
        "type": "3d_parametric",
        "x_expression": "(2 + cos(v))*cos(u)",
        "y_expression": "(2 + cos(v))*sin(u)",
        "z_expression": "sin(v)",
        "u_min": 0,
        "u_max": 2 * np.pi,
        "v_min": 0,
        "v_max": 2 * np.pi,
        "category": "3D参数曲面",
    },
}


def list_preset_plots() -> dict[str, Any]:
    """列出所有预设图像。"""
    categories = {}
    for key, plot in PRESET_PLOTS.items():
        cat = plot.get("category", "其他")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append({
            "key": key,
            "name": plot["name"],
            "type": plot.get("type", "2d"),
        })
    return {
        "presets": PRESET_PLOTS,
        "categories": categories,
    }
