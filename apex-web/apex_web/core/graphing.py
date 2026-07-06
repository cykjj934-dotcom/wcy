"""函数图像生成模块 - 支持2D和3D函数图像绘制。

基于 matplotlib 和 sympy，支持：
- 2D 函数图像（单函数、多函数对比）
- 2D 参数方程、极坐标
- 3D 曲面图、3D参数曲线
- 导数/积分可视化
- 交互式参数滑块（静态图版本）
"""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib
matplotlib.use('Agg')  # 非交互式后端
import matplotlib.pyplot as plt
import numpy as np
from sympy import sympify, Symbol, lambdify
from sympy.parsing.sympy_parser import parse_expr

from apex_math.parser import parse_expression


# 设置中文字体
def _setup_chinese_font():
    """设置matplotlib支持中文显示。"""
    import matplotlib.font_manager as fm
    # 尝试使用系统中文字体
    font_names = [
        'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei',
        'SimHei', 'WenQuanYi Micro Hei', 'Noto Sans CJK SC',
        'Arial Unicode MS',
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in font_names:
        if name in available:
            plt.rcParams['font.sans-serif'] = [name]
            break
    plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题


_setup_chinese_font()


def _expr_to_numpy(expr_str: str, var: str = 'x'):
    """将表达式字符串转换为numpy可计算的函数。"""
    try:
        expr = parse_expression(expr_str)
        x = Symbol(var)
        f = lambdify(x, expr, 'numpy')
        return f, expr
    except Exception as e:
        raise ValueError(f"表达式解析失败: {e}")


def plot_2d_function(
    expr: str,
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    color: str = '#3b8dd8',
    show_grid: bool = True,
    figsize: tuple[int, int] = (8, 5),
) -> dict[str, Any]:
    """绘制2D函数图像。

    Args:
        expr: 函数表达式，如 "x^2", "sin(x)"
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        color: 线条颜色
        show_grid: 是否显示网格
        figsize: 图像尺寸

    Returns:
        包含base64编码图像和信息的字典
    """
    try:
        f, sympy_expr = _expr_to_numpy(expr)
        x = np.linspace(x_min, x_max, num_points)
        y = f(x)

        fig, ax = plt.subplots(figsize=figsize, dpi=100)
        ax.plot(x, y, color=color, linewidth=2, label=f'y = {expr}')

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'函数图像: y = {expr}', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)

        if show_grid:
            ax.grid(True, alpha=0.3, linestyle='--')

        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color='black', linewidth=0.8, alpha=0.5)

        ax.legend(fontsize=11)
        ax.set_xlim(x_min, x_max)

        # 自动调整y轴范围，避免无穷大值
        y_finite = y[np.isfinite(y)]
        if len(y_finite) > 0:
            y_mean = np.mean(y_finite)
            y_std = np.std(y_finite)
            if y_std > 0:
                ax.set_ylim(max(y_mean - 5 * y_std, -100), min(y_mean + 5 * y_std, 100))

        plt.tight_layout()

        # 转换为base64
        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor='white')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            'success': True,
            'image': img_base64,
            'image_type': 'base64/png',
            'expression': expr,
            'x_range': [x_min, x_max],
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
        }


def plot_2d_functions(
    expressions: list[str],
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    title: str | None = None,
    colors: list[str] | None = None,
    show_grid: bool = True,
    figsize: tuple[int, int] = (8, 5),
) -> dict[str, Any]:
    """绘制多个2D函数图像进行对比。

    Args:
        expressions: 函数表达式列表
        x_min: x轴最小值
        x_max: x轴最大值
        num_points: 采样点数
        title: 图表标题
        colors: 颜色列表
        show_grid: 是否显示网格
        figsize: 图像尺寸

    Returns:
        包含base64编码图像的字典
    """
    default_colors = ['#3b8dd8', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6', '#1abc9c']
    if colors is None:
        colors = default_colors[:len(expressions)]

    try:
        fig, ax = plt.subplots(figsize=figsize, dpi=100)
        x = np.linspace(x_min, x_max, num_points)

        for i, expr in enumerate(expressions):
            f, _ = _expr_to_numpy(expr)
            y = f(x)
            color = colors[i % len(colors)]
            ax.plot(x, y, color=color, linewidth=2, label=f'y = {expr}')

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title('函数图像对比', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)

        if show_grid:
            ax.grid(True, alpha=0.3, linestyle='--')

        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color='black', linewidth=0.8, alpha=0.5)

        ax.legend(fontsize=11)
        ax.set_xlim(x_min, x_max)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor='white')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            'success': True,
            'image': img_base64,
            'image_type': 'base64/png',
            'expressions': expressions,
            'x_range': [x_min, x_max],
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
        }


def plot_3d_surface(
    expr: str,
    x_min: float = -5,
    x_max: float = 5,
    y_min: float = -5,
    y_max: float = 5,
    num_points: int = 100,
    title: str | None = None,
    cmap: str = 'viridis',
    figsize: tuple[int, int] = (9, 7),
) -> dict[str, Any]:
    """绘制3D曲面图。

    Args:
        expr: 二元函数表达式，如 "x^2 + y^2", "sin(sqrt(x^2+y^2))"
        x_min, x_max: x轴范围
        y_min, y_max: y轴范围
        num_points: 每个轴的采样点数
        title: 图表标题
        cmap: 颜色映射
        figsize: 图像尺寸

    Returns:
        包含base64编码图像的字典
    """
    try:
        # 解析表达式
        from sympy import symbols
        x_sym, y_sym = symbols('x y')
        expr_sym = parse_expression(expr)
        f = lambdify((x_sym, y_sym), expr_sym, 'numpy')

        x = np.linspace(x_min, x_max, num_points)
        y = np.linspace(y_min, y_max, num_points)
        X, Y = np.meshgrid(x, y)
        Z = f(X, Y)

        fig = plt.figure(figsize=figsize, dpi=100)
        ax = fig.add_subplot(111, projection='3d')

        surf = ax.plot_surface(X, Y, Z, cmap=cmap, alpha=0.8,
                               linewidth=0, antialiased=True)

        if title:
            ax.set_title(title, fontsize=14, fontweight='bold')
        else:
            ax.set_title(f'3D 曲面: z = {expr}', fontsize=14, fontweight='bold')

        ax.set_xlabel('x', fontsize=11)
        ax.set_ylabel('y', fontsize=11)
        ax.set_zlabel('z', fontsize=11)

        fig.colorbar(surf, ax=ax, shrink=0.5, aspect=10)

        # 调整视角
        ax.view_init(elev=30, azim=45)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor='white')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            'success': True,
            'image': img_base64,
            'image_type': 'base64/png',
            'expression': expr,
            'x_range': [x_min, x_max],
            'y_range': [y_min, y_max],
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
        }


def plot_derivative(
    expr: str,
    x_min: float = -10,
    x_max: float = 10,
    num_points: int = 1000,
    order: int = 1,
    figsize: tuple[int, int] = (8, 5),
) -> dict[str, Any]:
    """绘制函数及其导数图像。

    Args:
        expr: 原函数表达式
        x_min, x_max: x轴范围
        num_points: 采样点数
        order: 导数阶数
        figsize: 图像尺寸

    Returns:
        包含base64编码图像的字典
    """
    try:
        from sympy import diff, Symbol
        x_sym = Symbol('x')
        f_expr = parse_expression(expr)
        df_expr = diff(f_expr, x_sym, order)
        df_str = str(df_expr)

        f = lambdify(x_sym, f_expr, 'numpy')
        df = lambdify(x_sym, df_expr, 'numpy')

        x = np.linspace(x_min, x_max, num_points)
        y = f(x)
        dy = df(x)

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=figsize, dpi=100, sharex=True)

        # 原函数
        ax1.plot(x, y, color='#3b8dd8', linewidth=2, label=f'y = {expr}')
        ax1.set_title(f'原函数与{order}阶导数', fontsize=14, fontweight='bold')
        ax1.set_ylabel('y', fontsize=12)
        ax1.legend(fontsize=11)
        ax1.grid(True, alpha=0.3, linestyle='--')
        ax1.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)

        # 导数
        ax2.plot(x, dy, color='#e74c3c', linewidth=2, label=f"y' = {df_str}")
        ax2.set_xlabel('x', fontsize=12)
        ax2.set_ylabel("y'", fontsize=12)
        ax2.legend(fontsize=11)
        ax2.grid(True, alpha=0.3, linestyle='--')
        ax2.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor='white')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            'success': True,
            'image': img_base64,
            'image_type': 'base64/png',
            'expression': expr,
            'derivative': df_str,
            'order': order,
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
        }


def plot_integral(
    expr: str,
    a: float = 0,
    b: float = 5,
    x_min: float = -1,
    x_max: float = 6,
    num_points: int = 1000,
    figsize: tuple[int, int] = (8, 5),
) -> dict[str, Any]:
    """绘制定积分可视化（面积填充）。

    Args:
        expr: 函数表达式
        a: 积分下限
        b: 积分上限
        x_min, x_max: 显示的x轴范围
        num_points: 采样点数
        figsize: 图像尺寸

    Returns:
        包含base64编码图像和积分值的字典
    """
    try:
        from sympy import integrate, Symbol
        x_sym = Symbol('x')
        f_expr = parse_expression(expr)
        integral_value = integrate(f_expr, (x_sym, a, b))

        f = lambdify(x_sym, f_expr, 'numpy')
        x = np.linspace(x_min, x_max, num_points)
        y = f(x)

        fig, ax = plt.subplots(figsize=figsize, dpi=100)

        # 绘制函数曲线
        ax.plot(x, y, color='#3b8dd8', linewidth=2, label=f'y = {expr}')

        # 填充积分区域
        x_fill = np.linspace(a, b, num_points)
        y_fill = f(x_fill)
        ax.fill_between(x_fill, y_fill, alpha=0.3, color='#3b8dd8',
                        label=f'积分面积 = {float(integral_value):.4f}')

        ax.set_title(f'定积分可视化: ∫[{a}, {b}] {expr} dx', fontsize=14, fontweight='bold')
        ax.set_xlabel('x', fontsize=12)
        ax.set_ylabel('y', fontsize=12)
        ax.grid(True, alpha=0.3, linestyle='--')
        ax.axhline(y=0, color='black', linewidth=0.8, alpha=0.5)
        ax.axvline(x=a, color='#e74c3c', linewidth=1, linestyle='--', alpha=0.7)
        ax.axvline(x=b, color='#e74c3c', linewidth=1, linestyle='--', alpha=0.7)
        ax.legend(fontsize=11)

        plt.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', facecolor='white')
        plt.close(fig)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            'success': True,
            'image': img_base64,
            'image_type': 'base64/png',
            'expression': expr,
            'integral_value': float(integral_value),
            'lower': a,
            'upper': b,
        }
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
        }


# 可用的图像工具列表
GRAPH_TOOLS = {
    '2d-single': {
        'name': '2D 函数图像',
        'description': '绘制单个函数的2D图像',
        'icon': '📈',
        'params': [
            {'name': 'expr', 'label': '函数表达式', 'placeholder': '例如: x^2, sin(x), x^3-2x+1'},
            {'name': 'x_min', 'label': 'x最小值', 'placeholder': '默认 -10'},
            {'name': 'x_max', 'label': 'x最大值', 'placeholder': '默认 10'},
        ],
    },
    '2d-compare': {
        'name': '2D 函数对比',
        'description': '绘制多个函数图像进行对比',
        'icon': '📊',
        'params': [
            {'name': 'expressions', 'label': '函数列表（逗号分隔）', 'placeholder': '例如: x^2, x^3, sin(x)'},
            {'name': 'x_min', 'label': 'x最小值', 'placeholder': '默认 -10'},
            {'name': 'x_max', 'label': 'x最大值', 'placeholder': '默认 10'},
        ],
    },
    '3d-surface': {
        'name': '3D 曲面图',
        'description': '绘制二元函数的3D曲面图像',
        'icon': '🌐',
        'params': [
            {'name': 'expr', 'label': '二元函数表达式', 'placeholder': '例如: x^2 + y^2, sin(sqrt(x^2+y^2))'},
            {'name': 'x_min', 'label': 'x最小值', 'placeholder': '默认 -5'},
            {'name': 'x_max', 'label': 'x最大值', 'placeholder': '默认 5'},
            {'name': 'y_min', 'label': 'y最小值', 'placeholder': '默认 -5'},
            {'name': 'y_max', 'label': 'y最大值', 'placeholder': '默认 5'},
        ],
    },
    'derivative': {
        'name': '导数可视化',
        'description': '绘制函数及其导数图像',
        'icon': '📐',
        'params': [
            {'name': 'expr', 'label': '函数表达式', 'placeholder': '例如: x^3 - 3x'},
            {'name': 'order', 'label': '导数阶数', 'placeholder': '默认 1'},
            {'name': 'x_min', 'label': 'x最小值', 'placeholder': '默认 -10'},
            {'name': 'x_max', 'label': 'x最大值', 'placeholder': '默认 10'},
        ],
    },
    'integral': {
        'name': '定积分可视化',
        'description': '可视化定积分的面积',
        'icon': '∫',
        'params': [
            {'name': 'expr', 'label': '函数表达式', 'placeholder': '例如: x^2'},
            {'name': 'a', 'label': '积分下限', 'placeholder': '默认 0'},
            {'name': 'b', 'label': '积分上限', 'placeholder': '默认 5'},
        ],
    },
}


def list_graph_tools() -> dict[str, Any]:
    """列出所有可用的图像工具。"""
    return {
        'tools': GRAPH_TOOLS,
        'categories': {
            '2D 图像': ['2d-single', '2d-compare', 'derivative', 'integral'],
            '3D 图像': ['3d-surface'],
        },
    }
