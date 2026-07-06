"""函数图像生成模块 - 支持2D和3D函数图像绘制。

基于 matplotlib + SymPy，支持：
- 2D 函数图像（直角坐标、参数方程、极坐标）
- 3D 函数图像（曲面、参数曲面）
- 多函数对比
- 关键点标注（零点、极值、拐点）
- 交互式参数调节
"""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import numpy as np
from sympy import Symbol, sympify, lambdify, solve, diff, symbols
from sympy.parsing.sympy_parser import parse_expr

from apex_math.parser import parse_expression


# 设置中文字体
def _setup_chinese_font():
    """设置matplotlib中文字体，避免乱码。"""
    import matplotlib.font_manager as fm
    # 尝试常见的中文字体
    font_candidates = [
        'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei',
        'SimHei', 'Arial Unicode MS', 'Noto Sans CJK SC',
    ]
    available_fonts = [f.name for f in fm.fontManager.ttflist]
    for font in font_candidates:
        if font in available_fonts:
            plt.rcParams['font.sans-serif'] = [font]
            plt.rcParams['axes.unicode_minus'] = False
            return True
    return False


_setup_chinese_font()


def plot_2d_function(
    expr_str: str,
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    show_zeros: bool = True,
    show_extrema: bool = True,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制2D函数图像。

    Args:
        expr_str: 函数表达式，如 "x^2 - 2*x + 1"
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        show_zeros: 是否标注零点
        show_extrema: 是否标注极值点
        grid: 是否显示网格
        figsize: 图像尺寸

    Returns:
        包含图像base64、关键点信息的字典
    """
    try:
        # 解析表达式
        expr = parse_expression(expr_str)
        x = Symbol('x')

        # 转换为数值函数
        f = lambdify(x, expr, 'numpy')

        # 生成数据点
        x_vals = np.linspace(x_min, x_max, num_points)
        y_vals = f(x_vals)

        # 创建图像
        fig, ax = plt.subplots(figsize=figsize)

        # 绘制函数曲线
        ax.plot(x_vals, y_vals, 'b-', linewidth=2, label=f'y = {expr_str}')

        # 标注零点
        zeros = []
        if show_zeros:
            try:
                zero_points = solve(expr, x)
                for z in zero_points:
                    try:
                        z_val = float(z)
                        if x_min <= z_val <= x_max:
                            ax.plot(z_val, 0, 'ro', markersize=8)
                            ax.annotate(f'({z_val:.2f}, 0)', (z_val, 0),
                                       textcoords="offset points", xytext=(0, 10),
                                       ha='center', fontsize=9, color='red')
                            zeros.append({'x': z_val, 'y': 0})
                    except (TypeError, ValueError):
                        pass
            except Exception:
                pass

        # 标注极值点
        extrema = []
        if show_extrema:
            try:
                derivative = diff(expr, x)
                critical_points = solve(derivative, x)
                for cp in critical_points:
                    try:
                        cp_val = float(cp)
                        if x_min <= cp_val <= x_max:
                            y_val = float(expr.subs(x, cp_val))
                            # 判断极大还是极小
                            second_deriv = diff(derivative, x)
                            second_deriv_val = float(second_deriv.subs(x, cp_val))
                            if second_deriv_val > 0:
                                marker = 'go'
                                label_text = f'极小值'
                            elif second_deriv_val < 0:
                                marker = 'mo'
                                label_text = f'极大值'
                            else:
                                marker = 'yo'
                                label_text = f'驻点'
                            ax.plot(cp_val, y_val, marker, markersize=8)
                            ax.annotate(f'{label_text}\\n({cp_val:.2f}, {y_val:.2f})',
                                       (cp_val, y_val),
                                       textcoords="offset points", xytext=(0, 10),
                                       ha='center', fontsize=9)
                            extrema.append({'x': cp_val, 'y': y_val, 'type': label_text})
                    except (TypeError, ValueError):
                        pass
            except Exception:
                pass

        # 设置图表样式
        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'函数图像: y = {expr_str}', fontsize=14, fontweight='bold')

        if grid:
            ax.grid(True, alpha=0.3)

        ax.axhline(y=0, color='k', linestyle='-', linewidth=0.5)
        ax.axvline(x=0, color='k', linestyle='-', linewidth=0.5)
        ax.legend()
        ax.set_xlim(x_min, x_max)

        # 自动调整y轴范围
        y_valid = y_vals[np.isfinite(y_vals)]
        if len(y_valid) > 0:
            y_margin = (np.max(y_valid) - np.min(y_valid)) * 0.1
            ax.set_ylim(np.min(y_valid) - y_margin, np.max(y_valid) + y_margin)

        plt.tight_layout()

        # 保存为base64
        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return {
            'success': True,
            'image': img_base64,
            'expression': expr_str,
            'x_range': [x_min, x_max],
            'zeros': zeros,
            'extrema': extrema,
        }

    except Exception as e:
        plt.close('all')
        return {
            'success': False,
            'error': str(e),
        }


def plot_2d_functions(
    expr_list: list[str],
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    labels: list[str] | None = None,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制多个2D函数进行对比。

    Args:
        expr_list: 函数表达式列表
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        labels: 标签列表
        grid: 是否显示网格
        figsize: 图像尺寸

    Returns:
        包含图像base64的字典
    """
    try:
        x = Symbol('x')
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']

        fig, ax = plt.subplots(figsize=figsize)
        x_vals = np.linspace(x_min, x_max, num_points)

        for i, expr_str in enumerate(expr_list):
            try:
                expr = parse_expression(expr_str)
                f = lambdify(x, expr, 'numpy')
                y_vals = f(x_vals)
                label = labels[i] if labels and i < len(labels) else f'y = {expr_str}'
                ax.plot(x_vals, y_vals, color=colors[i % len(colors)],
                       linewidth=2, label=label)
            except Exception as e:
                ax.plot([], [], color=colors[i % len(colors)],
                       label=f'{expr_str} (错误: {e})')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title('函数对比', fontsize=14, fontweight='bold')

        if grid:
            ax.grid(True, alpha=0.3)

        ax.axhline(y=0, color='k', linestyle='-', linewidth=0.5)
        ax.axvline(x=0, color='k', linestyle='-', linewidth=0.5)
        ax.legend()
        ax.set_xlim(x_min, x_max)

        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return {
            'success': True,
            'image': img_base64,
            'expressions': expr_list,
            'x_range': [x_min, x_max],
        }

    except Exception as e:
        plt.close('all')
        return {
            'success': False,
            'error': str(e),
        }


def plot_3d_surface(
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
    """绘制3D曲面图。

    Args:
        expr_str: 二元函数表达式，如 "x^2 + y^2"
        x_min, x_max: x轴范围
        y_min, y_max: y轴范围
        num_points: 每维采样点数
        title: 图表标题
        cmap: 颜色映射
        figsize: 图像尺寸

    Returns:
        包含图像base64的字典
    """
    try:
        from mpl_toolkits.mplot3d import Axes3D

        x, y = symbols('x y')
        expr = parse_expression(expr_str)
        f = lambdify((x, y), expr, 'numpy')

        X = np.linspace(x_min, x_max, num_points)
        Y = np.linspace(y_min, y_max, num_points)
        X, Y = np.meshgrid(X, Y)
        Z = f(X, Y)

        fig = plt.figure(figsize=figsize)
        ax = fig.add_subplot(111, projection='3d')

        surf = ax.plot_surface(X, Y, Z, cmap=cmap, alpha=0.8,
                              linewidth=0, antialiased=True)

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        ax.set_zlabel('z', fontsize=12)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'3D曲面: z = {expr_str}', fontsize=14, fontweight='bold')

        fig.colorbar(surf, shrink=0.5, aspect=5)

        # 设置视角
        ax.view_init(elev=30, azim=45)

        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return {
            'success': True,
            'image': img_base64,
            'expression': expr_str,
            'x_range': [x_min, x_max],
            'y_range': [y_min, y_max],
        }

    except Exception as e:
        plt.close('all')
        return {
            'success': False,
            'error': str(e),
        }


def plot_parametric_2d(
    x_expr_str: str,
    y_expr_str: str,
    t_min: float = 0,
    t_max: float = 2 * np.pi,
    num_points: int = 1000,
    title: str | None = None,
    grid: bool = True,
    figsize: tuple[int, int] = (8, 6),
) -> dict[str, Any]:
    """绘制2D参数方程图像。

    Args:
        x_expr_str: x关于t的表达式
        y_expr_str: y关于t的表达式
        t_min, t_max: 参数范围
        num_points: 采样点数
        title: 图表标题
        grid: 是否显示网格
        figsize: 图像尺寸

    Returns:
        包含图像base64的字典
    """
    try:
        t = Symbol('t')
        x_expr = parse_expression(x_expr_str)
        y_expr = parse_expression(y_expr_str)

        x_func = lambdify(t, x_expr, 'numpy')
        y_func = lambdify(t, y_expr, 'numpy')

        t_vals = np.linspace(t_min, t_max, num_points)
        x_vals = x_func(t_vals)
        y_vals = y_func(t_vals)

        fig, ax = plt.subplots(figsize=figsize)
        ax.plot(x_vals, y_vals, 'b-', linewidth=2)

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'参数方程图像', fontsize=14, fontweight='bold')

        if grid:
            ax.grid(True, alpha=0.3)

        ax.axhline(y=0, color='k', linestyle='-', linewidth=0.5)
        ax.axvline(x=0, color='k', linestyle='-', linewidth=0.5)

        # 等比例
        ax.set_aspect('equal', adjustable='box')

        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return {
            'success': True,
            'image': img_base64,
            'x_expression': x_expr_str,
            'y_expression': y_expr_str,
            't_range': [t_min, t_max],
        }

    except Exception as e:
        plt.close('all')
        return {
            'success': False,
            'error': str(e),
        }


def plot_polar(
    expr_str: str,
    theta_min: float = 0,
    theta_max: float = 2 * np.pi,
    num_points: int = 1000,
    title: str | None = None,
    figsize: tuple[int, int] = (8, 8),
) -> dict[str, Any]:
    """绘制极坐标图像。

    Args:
        expr_str: r关于θ的表达式
        theta_min, theta_max: 角度范围
        num_points: 采样点数
        title: 图表标题
        figsize: 图像尺寸

    Returns:
        包含图像base64的字典
    """
    try:
        theta = Symbol('theta')
        expr = parse_expression(expr_str.replace('theta', 'θ').replace('θ', 'theta'))
        r_func = lambdify(theta, expr, 'numpy')

        theta_vals = np.linspace(theta_min, theta_max, num_points)
        r_vals = r_func(theta_vals)

        fig, ax = plt.subplots(figsize=figsize, subplot_kw={'projection': 'polar'})
        ax.plot(theta_vals, r_vals, 'b-', linewidth=2)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
        else:
            ax.set_title(f'极坐标图像: r = {expr_str}', fontsize=14, fontweight='bold', pad=20)

        ax.grid(True, alpha=0.3)

        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)

        return {
            'success': True,
            'image': img_base64,
            'expression': expr_str,
            'theta_range': [theta_min, theta_max],
        }

    except Exception as e:
        plt.close('all')
        return {
            'success': False,
            'error': str(e),
        }


# 图像工具目录
GRAPH_TOOLS = {
    "2d-function": {
        "name": "2D函数图像",
        "description": "绘制一元函数图像，自动标注零点和极值点",
        "icon": "📈",
        "params": [
            {"name": "expr", "label": "函数表达式", "placeholder": "例如：x^2 - 2*x + 1"},
            {"name": "x_min", "label": "x最小值", "placeholder": "默认 -10"},
            {"name": "x_max", "label": "x最大值", "placeholder": "默认 10"},
            {"name": "show_zeros", "label": "标注零点", "placeholder": "true/false"},
            {"name": "show_extrema", "label": "标注极值", "placeholder": "true/false"},
        ],
    },
    "2d-compare": {
        "name": "函数对比",
        "description": "同时绘制多个函数进行对比",
        "icon": "📊",
        "params": [
            {"name": "exprs", "label": "函数列表（逗号分隔）", "placeholder": "例如：x^2, x^3, sin(x)"},
            {"name": "x_min", "label": "x最小值", "placeholder": "默认 -10"},
            {"name": "x_max", "label": "x最大值", "placeholder": "默认 10"},
        ],
    },
    "3d-surface": {
        "name": "3D曲面",
        "description": "绘制二元函数的3D曲面图",
        "icon": "🌐",
        "params": [
            {"name": "expr", "label": "二元函数表达式", "placeholder": "例如：x^2 + y^2"},
            {"name": "x_min", "label": "x最小值", "placeholder": "默认 -5"},
            {"name": "x_max", "label": "x最大值", "placeholder": "默认 5"},
            {"name": "y_min", "label": "y最小值", "placeholder": "默认 -5"},
            {"name": "y_max", "label": "y最大值", "placeholder": "默认 5"},
        ],
    },
    "parametric": {
        "name": "参数方程",
        "description": "绘制2D参数方程图像",
        "icon": "🔄",
        "params": [
            {"name": "x_expr", "label": "x(t)表达式", "placeholder": "例如：cos(t)"},
            {"name": "y_expr", "label": "y(t)表达式", "placeholder": "例如：sin(t)"},
            {"name": "t_min", "label": "t最小值", "placeholder": "默认 0"},
            {"name": "t_max", "label": "t最大值", "placeholder": "默认 2π"},
        ],
    },
    "polar": {
        "name": "极坐标",
        "description": "绘制极坐标函数图像",
        "icon": "🎯",
        "params": [
            {"name": "expr", "label": "r(θ)表达式", "placeholder": "例如：1 + cos(theta)"},
            {"name": "theta_min", "label": "θ最小值", "placeholder": "默认 0"},
            {"name": "theta_max", "label": "θ最大值", "placeholder": "默认 2π"},
        ],
    },
}


def list_graph_tools() -> dict[str, Any]:
    """列出所有图像工具。"""
    return {
        "tools": GRAPH_TOOLS,
        "categories": {
            "2D图像": ["2d-function", "2d-compare", "parametric", "polar"],
            "3D图像": ["3d-surface"],
        },
    }
