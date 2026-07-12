"""为立体几何题目自动生成三维示意图。

支持形状：
- 正方体 ABCD-A₁B₁C₁D₁
- 长方体
- 四棱锥 P-ABCD（矩形底面）
- 三棱锥 P-ABC
- 直三棱柱 ABC-A₁B₁C₁
- 正四面体
- 圆柱
- 圆锥

自动从题目文本中提取：顶点标签、特殊点（中点）、棱长、标注信息。
优化特性：
- 智能视角调整，每个形状都有最佳观察角度
- 高清渲染（200 DPI）
- 标签智能定位，避免遮挡
- 双主题支持（深色/浅色）
- 更准确的隐藏线判断
"""

from __future__ import annotations

import re
import base64
import io
import math
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np

# ── 字体设置 ─────────────────────────────────────────────────────
def _setup_font():
    import matplotlib.font_manager as fm
    available = {f.name for f in fm.fontManager.ttflist}
    # 优先选择支持完整字符集的字体
    for name in ['Arial Unicode MS', 'PingFang SC', 'Hiragino Sans GB', 
                 'STHeiti', 'Noto Sans CJK SC', 'DejaVu Sans']:
        if name in available:
            plt.rcParams['font.sans-serif'] = [name]
            break
    plt.rcParams['axes.unicode_minus'] = False
    # 不强制字重，让系统自动选择

_setup_font()


# ── 颜色配置 ─────────────────────────────────────────────────────
# 深色主题（默认，与网页卡片底色一致）
_COLORS_DARK = {
    'edge': '#4f9ef8',          # 主棱线——发光蓝
    'edge_dim': '#2d6096',      # 暗侧棱线
    'face_bottom': '#1a3a5c',   # 底面填充
    'face_side': '#122a44',     # 侧面填充
    'point': '#f472b6',         # 顶点——粉色
    'label': '#e2e8f0',         # 标注文字——浅白
    'spec_line': '#fbbf24',     # 特殊边——金色
    'dashed': '#475569',        # 虚线
    'background': '#111318',    # 深色背景
}

# 浅色主题（备用）
_COLORS_LIGHT = {
    'edge': '#2563eb',          # 主棱线——蓝色
    'edge_dim': '#93c5fd',      # 暗侧棱线
    'face_bottom': '#dbeafe',   # 底面填充
    'face_side': '#eff6ff',     # 侧面填充
    'point': '#ec4899',         # 顶点——粉色
    'label': '#1e293b',         # 标注文字——深灰
    'spec_line': '#f59e0b',     # 特殊边——金色
    'dashed': '#94a3b8',        # 虚线
    'background': '#ffffff',    # 白色背景
}

_COLORS = _COLORS_DARK  # 默认使用深色主题


# ── 各形状最佳视角配置 ───────────────────────────────────────────
_VIEW_CONFIGS = {
    'cube': {'elev': 20, 'azim': -55},      # 正方体：稍低视角，看清三个面
    'cuboid': {'elev': 18, 'azim': -55},    # 长方体：稍低视角
    'pyramid4': {'elev': 25, 'azim': -60},  # 四棱锥：稍高视角，看清底面
    'pyramid3': {'elev': 35, 'azim': -65},  # 三棱锥：更高视角，更大方位角拉开P和C
    'prism3': {'elev': 22, 'azim': -55},    # 三棱柱
    'tetrahedron': {'elev': 35, 'azim': -45},  # 正四面体
    'cylinder': {'elev': 20, 'azim': -60},  # 圆柱
    'cone': {'elev': 25, 'azim': -55},      # 圆锥
}


# ── 正则 ────────────────────────────────────────────────────────
_RE_LABEL = re.compile(r'(?<![A-Za-z\\])([A-Z](?:_?\d)?)(?![A-Za-z0-9_])')

# 正方体/长方体
_RE_CUBE = re.compile(r'(?:正方体|长方体|立方体)\s*\$?\s*([A-Z])([A-Z])([A-Z])([A-Z])\s*-\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)')
_RE_CUBE2 = re.compile(r'([A-Z])([A-Z])([A-Z])([A-Z])\s*-\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)')

# 四棱锥 P-ABCD
_RE_PYRAMID4 = re.compile(r'四棱锥\s*\$?\s*([A-Z])\s*-\s*([A-Z])([A-Z])([A-Z])([A-Z])')

# 三棱锥 P-ABC
_RE_PYRAMID3 = re.compile(r'三棱锥\s*\$?\s*(?:P\s*-\s*)?([A-Z])\s*-\s*([A-Z])([A-Z])([A-Z])')

# 三棱柱 ABC-A₁B₁C₁
_RE_PRISM3 = re.compile(r'(?:直)?三棱柱\s*\$?\s*([A-Z])([A-Z])([A-Z])\s*-\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)')

# 正四面体
_RE_TETRAHEDRON = re.compile(r'正四面体')

# 圆柱
_RE_CYLINDER = re.compile(r'圆柱')

# 圆锥
_RE_CONE = re.compile(r'圆锥')

# 中点: "E为DD₁的中点" → E on DD₁
_RE_MIDPOINT = re.compile(r'([A-Z](?:_?\d)?)\s*(?:为|是)\s*(?:棱|线段)?\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)\s*(?:的?)中点')

# "E、F分别为AB、BC的中点"
_RE_TWO_MIDPOINTS = re.compile(r'([A-Z](?:_?\d)?)、([A-Z](?:_?\d)?)分别为\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)\s*[、,，]?\s*([A-Z](?:_?\d)?)([A-Z](?:_?\d)?)\s*(?:的?)中点')

# 棱长
_RE_EDGE = re.compile(r'(?:正方体|长方体|立方体)[^。.]*?棱长(?:为|是)\s*(\d+\.?\d*|[aA])')
_RE_EDGE2 = re.compile(r'棱长(?:为|是)\s*(\d+\.?\d*)')

# 尺寸: PA=AD=2, AB=1
_RE_SIDE_VAL = re.compile(r'([A-Z]+(?:_?\d)?)\s*=\s*(\d+\.?\d*)')


def _extract_dimensions(text: str) -> list[float]:
    """从题文中提取边长数值（过滤角度等噪声）。"""
    clean = text
    dims = []
    seen_names = set()
    for m in _RE_SIDE_VAL.finditer(clean):
        name = m.group(1)
        val = float(m.group(2))
        # 跳过 90,180 这类角度值
        if val > 88 and val < 182 and name not in ('PA', 'PB', 'PC', 'AB', 'BC', 'AC', 'AD'):
            continue
        if val == 90 or val == 180:
            continue
        if name not in seen_names:
            dims.append(val)
            seen_names.add(name)
    return dims


def _clean(text: str) -> str:
    return (text or '').replace('$', '').replace('\\', '')


def _parse_points(text: str) -> dict[str, dict]:
    """从文本中提取特殊点：
    E为DD₁的中点 → {"E": {"type": "midpoint", "on": ["D", "D₁"]}}
    """
    clean = _clean(text)
    points = {}
    
    # 模式1: 单点定义
    for m in _RE_MIDPOINT.finditer(clean):
        pt = m.group(1)
        a, b = m.group(2), m.group(3)
        a_label = a.replace('_', '')
        b_label = b.replace('_', '')
        if pt not in points:
            points[pt] = {'type': 'midpoint', 'on': [a_label, b_label]}
    
    # 模式2: 两点定义 "E、F分别为AB、BC的中点"
    for m in _RE_TWO_MIDPOINTS.finditer(clean):
        pt1, pt2 = m.group(1), m.group(2)
        a1, b1 = m.group(3), m.group(4)
        a2, b2 = m.group(5), m.group(6)
        if pt1 not in points:
            points[pt1.replace('_','')] = {'type': 'midpoint', 'on': [a1.replace('_',''), b1.replace('_','')]}
        if pt2 not in points:
            points[pt2.replace('_','')] = {'type': 'midpoint', 'on': [a2.replace('_',''), b2.replace('_','')]}
    
    return points


def _safe_label(s: str) -> str:
    """清理顶点标签：使用普通数字下标以确保字体兼容性。
    D_1 → D₁（如果字体支持），否则使用 D₁ 的 Unicode 下标
    为了最大兼容性，使用 LaTeX 风格的下标渲染
    """
    s = s.strip()
    # 使用 matplotlib 的 mathtext 来渲染下标，确保跨平台兼容性
    m = re.match(r'([A-Z])(\d+)', s)
    if m:
        # 使用 LaTeX 数学模式渲染下标，保证所有字体都能正确显示
        return f"${m.group(1)}_{{{m.group(2)}}}$"
    return s


def _get_label_offsets(shape: str) -> dict[str, tuple[float, float, float]]:
    """为每种形状的每个顶点定义标签偏移方向。
    
    基于标准视角（elev≈20-30°, azim≈-50--60°）优化。
    原则：
    - 前面的点：向前偏移（z减小）
    - 后面的点：向后偏移（z增大）但幅度小，避免重叠
    - 左面的点：向左偏移（x减小）
    - 右面的点：向右偏移（x增大）但幅度小，避免被截断
    - 底面的点：向下偏移（y减小）
    - 顶面的点：向上偏移（y增大）
    """
    if shape in ('cube', 'cuboid'):
        return {
            # 底面四个点（y=0）
            'A': (-0.18, -0.12, -0.18),   # 左前下：向左前下偏移（明显）
            'B': (0.12, -0.12, -0.18),    # 右前下：向右前下偏移（x幅度小，防截断）
            'C': (0.12, -0.12, 0.1),      # 右后下：向右后下偏移（z幅度小，防重叠）
            'D': (-0.18, -0.12, 0.1),     # 左后下：向左后下偏移（z幅度小）
            # 顶面四个点（y=a）
            'A1': (-0.18, 0.1, -0.18),    # 左前上：向左前上偏移
            'B1': (0.12, 0.1, -0.18),     # 右前上：向右前上偏移（x幅度小）
            'C1': (0.12, 0.1, 0.1),       # 右后上：向右后上偏移（z幅度小，防重叠）
            'D1': (-0.18, 0.1, 0.1),      # 左后上：向左后上偏移
            # Unicode 下标版本
            'A₁': (-0.18, 0.1, -0.18),
            'B₁': (0.12, 0.1, -0.18),
            'C₁': (0.12, 0.1, 0.1),
            'D₁': (-0.18, 0.1, 0.1),
        }
    elif shape == 'pyramid4':
        return {
            'A': (-0.18, -0.1, -0.18),
            'B': (0.12, -0.1, -0.18),
            'C': (0.12, -0.1, 0.1),
            'D': (-0.18, -0.1, 0.1),
            'P': (0.0, 0.15, 0.0),    # 顶点：向上偏移
        }
    elif shape in ('pyramid3', 'tetrahedron'):
        return {
            'A': (-0.25, -0.12, -0.15),   # 左前下
            'B': (0.18, -0.12, -0.15),    # 右前下
            'C': (0.0, -0.12, 0.28),      # 后下（z偏移加大）
            'P': (0.0, 0.28, 0.0),        # 顶点（向上加大偏移，远离C）
        }
    elif shape == 'prism3':
        return {
            # 底面
            'A': (-0.18, -0.1, -0.12),
            'B': (0.12, -0.1, -0.12),
            'C': (0.0, -0.1, 0.18),
            # 顶面
            'A1': (-0.18, 0.1, -0.12),
            'B1': (0.12, 0.1, -0.12),
            'C1': (0.0, 0.1, 0.18),
            # Unicode 下标版本
            'A₁': (-0.18, 0.1, -0.12),
            'B₁': (0.12, 0.1, -0.12),
            'C₁': (0.0, 0.1, 0.18),
        }
    else:
        return {}


# ══════════════════════════════════════════════════════════════════
#  形状生成器
# ══════════════════════════════════════════════════════════════════

def _make_cube(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """正方体：ABCD-A₁B₁C₁D₁，棱长从题目提取，默认2"""
    clean = _clean(text)
    
    # 提取棱长
    edge = 2.0
    m = _RE_EDGE.search(clean) or _RE_EDGE2.search(clean)
    if m:
        v = m.group(1)
        if v.lower() != 'a':
            edge = float(v)
    
    a = edge
    vertices = {
        'A':  np.array([0, 0, 0]),
        'B':  np.array([a, 0, 0]),
        'C':  np.array([a, 0, a]),
        'D':  np.array([0, 0, a]),
        'A1': np.array([0, a, 0]),
        'B1': np.array([a, a, 0]),
        'C1': np.array([a, a, a]),
        'D1': np.array([0, a, a]),
        'A₁': np.array([0, a, 0]),
        'B₁': np.array([a, a, 0]),
        'C₁': np.array([a, a, a]),
        'D₁': np.array([0, a, a]),
    }
    
    return vertices


def _make_cuboid(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """长方体"""
    clean = _clean(text)
    
    wx = 3.0  # AB边
    wy = 2.0  # 高度
    wz = 1.5  # AD边  
    
    dims = _extract_dimensions(clean)
    if len(dims) >= 2:
        wx, wz = dims[0], dims[1]
    if len(dims) >= 3:
        wy = dims[2]
    
    vertices = {
        'A':  np.array([0, 0, 0]),
        'B':  np.array([wx, 0, 0]),
        'C':  np.array([wx, 0, wz]),
        'D':  np.array([0, 0, wz]),
        'A1': np.array([0, wy, 0]),
        'B1': np.array([wx, wy, 0]),
        'C1': np.array([wx, wy, wz]),
        'D1': np.array([0, wy, wz]),
        'A₁': np.array([0, wy, 0]),
        'B₁': np.array([wx, wy, 0]),
        'C₁': np.array([wx, wy, wz]),
        'D₁': np.array([0, wy, wz]),
    }
    return vertices


def _make_pyramid4(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """四棱锥 P-ABCD"""
    clean = _clean(text)
    
    # 底面尺寸
    ab, ad = 2.0, 2.0
    dims = _extract_dimensions(clean)
    if len(dims) >= 2:
        ab = dims[0]
        ad = dims[1]
    
    height = 2.0
    if len(dims) >= 3:
        height = dims[2]
    
    vertices = {
        'A': np.array([0, 0, 0]),
        'B': np.array([ab, 0, 0]),
        'C': np.array([ab, 0, ad]),
        'D': np.array([0, 0, ad]),
        'P': np.array([ab/2, height, ad/2]),
    }
    return vertices


def _make_pyramid3(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """三棱锥 P-ABC"""
    clean = _clean(text)
    
    dims = _extract_dimensions(clean)
    
    ab = dims[0] if len(dims) > 0 else 2.0
    bc = dims[1] if len(dims) > 1 else 2.0
    pa = dims[2] if len(dims) > 2 else 2.0
    
    vertices = {
        'A': np.array([0, 0, 0]),
        'B': np.array([ab, 0, 0]),
        'C': np.array([0, 0, bc]),
        'P': np.array([0, pa, 0]),
    }
    
    # Check if AB ⊥ BC
    if 'AB' in clean and '⊥' in clean and 'BC' in clean:
        vertices['C'] = np.array([ab, 0, bc])
    
    return vertices


def _make_prism3(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """直三棱柱 ABC-A₁B₁C₁"""
    clean = _clean(text)
    
    dims = _extract_dimensions(clean)
    
    ab = dims[0] if len(dims) > 0 else 2.0
    ac = dims[1] if len(dims) > 1 else 1.5
    height = dims[2] if len(dims) > 2 else 2.0
    
    # 检查直角特征
    if '∠BAC' in clean and '90' in clean:
        vertices = {
            'A':  np.array([0, 0, 0]),
            'B':  np.array([ab, 0, 0]),
            'C':  np.array([0, ac, 0]),
            'A1': np.array([0, height, 0]),
            'B1': np.array([ab, height, 0]),
            'C1': np.array([0, height, ac]),
            'A₁': np.array([0, height, 0]),
            'B₁': np.array([ab, height, 0]),
            'C₁': np.array([0, height, ac]),
        }
    elif '∠ACB' in clean and '90' in clean:
        vertices = {
            'A':  np.array([0, 0, 0]),
            'B':  np.array([ab, 0, 0]),
            'C':  np.array([ab/2, 0, ac]),
            'A1': np.array([0, height, 0]),
            'B1': np.array([ab, height, 0]),
            'C1': np.array([ab/2, height, ac]),
            'A₁': np.array([0, height, 0]),
            'B₁': np.array([ab, height, 0]),
            'C₁': np.array([ab/2, height, ac]),
        }
    else:
        vertices = {
            'A':  np.array([0, 0, 0]),
            'B':  np.array([ab, 0, 0]),
            'C':  np.array([ab/2, ac, 0]),
            'A1': np.array([0, height, 0]),
            'B1': np.array([ab, height, 0]),
            'C1': np.array([ab/2, height, ac]),
            'A₁': np.array([0, height, 0]),
            'B₁': np.array([ab, height, 0]),
            'C₁': np.array([ab/2, height, ac]),
        }
    
    return vertices


def _make_tetrahedron(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """正四面体"""
    clean = _clean(text)
    
    edge = 2.0
    dims = _extract_dimensions(clean)
    if dims:
        edge = dims[0]
    
    # 正四面体坐标
    a = edge
    h = a * np.sqrt(2/3)  # 高度
    
    vertices = {
        'A': np.array([0, 0, 0]),
        'B': np.array([a, 0, 0]),
        'C': np.array([a/2, 0, a * np.sqrt(3)/2]),
        'P': np.array([a/2, h, a * np.sqrt(3)/6]),
    }
    return vertices


def _make_cylinder(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """圆柱（返回参数，实际绘制用特殊函数）"""
    clean = _clean(text)
    
    dims = _extract_dimensions(clean)
    radius = dims[0] if len(dims) > 0 else 1.0
    height = dims[1] if len(dims) > 1 else 2.0
    
    return {
        '_type': 'cylinder',
        'radius': radius,
        'height': height,
    }


def _make_cone(text: str, ax: Axes3D) -> dict[str, np.ndarray]:
    """圆锥（返回参数，实际绘制用特殊函数）"""
    clean = _clean(text)
    
    dims = _extract_dimensions(clean)
    radius = dims[0] if len(dims) > 0 else 1.0
    height = dims[1] if len(dims) > 1 else 2.0
    
    return {
        '_type': 'cone',
        'radius': radius,
        'height': height,
    }


def _compute_special_points(vertices: dict[str, np.ndarray], text: str) -> dict[str, np.ndarray]:
    """计算特殊点位置（中点等）。"""
    points = _parse_points(text)
    result = {}
    for pt, info in points.items():
        if info['type'] == 'midpoint':
            a, b = info['on']
            pos_a = vertices.get(a)
            if pos_a is None:
                pos_a = result.get(a)
            pos_b = vertices.get(b)
            if pos_b is None:
                pos_b = result.get(b)
            if pos_a is not None and pos_b is not None:
                result[pt] = (pos_a + pos_b) / 2.0
    return result


def _is_edge_visible(v1_name: str, v2_name: str, shape: str, 
                     elev: float, azim: float) -> bool:
    """判断棱是否可见（简化的隐藏线判断）。
    
    基于视角和顶点位置的简化判断。
    返回 True 表示可见（实线），False 表示不可见（虚线）。
    """
    # 这是一个简化版本，基于常见视角下的经验判断
    # 更精确的判断需要计算法向量和视角方向的点积
    
    # 对于 elev=20-30, azim=-50--60 的常见视角：
    # - 前面和右面的棱可见
    # - 后面和左面的棱不可见
    
    # 简化：根据形状和棱的位置来判断
    if shape in ('cube', 'cuboid'):
        # 不可见的棱：后面的边
        hidden_edges = [
            {'A', 'D'}, {'C', 'D'}, {'D', 'D1'}, {'D', 'D₁'},
            {'A1', 'D1'}, {'C1', 'D1'}, {'A₁', 'D₁'}, {'C₁', 'D₁'},
        ]
        return {v1_name, v2_name} not in hidden_edges
    
    if shape == 'pyramid4':
        hidden_edges = [{'C', 'D'}, {'D', 'A'}]
        return {v1_name, v2_name} not in hidden_edges
    
    if shape == 'pyramid3':
        hidden_edges = [{'C', 'A'}]
        return {v1_name, v2_name} not in hidden_edges
    
    if shape == 'prism3':
        hidden_edges = [{'C', 'A'}, {'C1', 'A1'}, {'C₁', 'A₁'}]
        return {v1_name, v2_name} not in hidden_edges
    
    return True


# ══════════════════════════════════════════════════════════════════
#  特殊形状绘制函数
# ══════════════════════════════════════════════════════════════════

def _draw_cylinder(ax, radius: float, height: float):
    """绘制圆柱。"""
    # 生成圆柱侧面
    theta = np.linspace(0, 2*np.pi, 50)
    z = np.linspace(0, height, 2)
    theta_grid, z_grid = np.meshgrid(theta, z)
    x_grid = radius * np.cos(theta_grid)
    y_grid = z_grid
    z_grid = radius * np.sin(theta_grid)
    
    ax.plot_surface(x_grid, y_grid, z_grid, 
                    color=_COLORS['edge'], alpha=0.3, 
                    edgecolor=_COLORS['edge'], linewidth=0.5)
    
    # 上下底面
    theta_circle = np.linspace(0, 2*np.pi, 50)
    x_circle = radius * np.cos(theta_circle)
    z_circle = radius * np.sin(theta_circle)
    
    # 底面
    ax.plot(x_circle, np.zeros_like(x_circle), z_circle, 
            color=_COLORS['edge'], linewidth=2)
    
    # 顶面
    ax.plot(x_circle, np.full_like(x_circle, height), z_circle, 
            color=_COLORS['edge'], linewidth=2)
    
    # 中心轴（虚线）
    ax.plot([0, 0], [0, height], [0, 0], 
            color=_COLORS['dashed'], linestyle='--', linewidth=1)


def _draw_cone(ax, radius: float, height: float):
    """绘制圆锥。"""
    # 生成圆锥侧面
    theta = np.linspace(0, 2*np.pi, 50)
    r = np.linspace(0, radius, 2)
    theta_grid, r_grid = np.meshgrid(theta, r)
    x_grid = r_grid * np.cos(theta_grid)
    y_grid = (1 - r_grid/radius) * height
    z_grid = r_grid * np.sin(theta_grid)
    
    ax.plot_surface(x_grid, y_grid, z_grid, 
                    color=_COLORS['edge'], alpha=0.3, 
                    edgecolor=_COLORS['edge'], linewidth=0.5)
    
    # 底面圆
    theta_circle = np.linspace(0, 2*np.pi, 50)
    x_circle = radius * np.cos(theta_circle)
    z_circle = radius * np.sin(theta_circle)
    ax.plot(x_circle, np.zeros_like(x_circle), z_circle, 
            color=_COLORS['edge'], linewidth=2)
    
    # 中心轴（虚线）
    ax.plot([0, 0], [0, height], [0, 0], 
            color=_COLORS['dashed'], linestyle='--', linewidth=1)


# ══════════════════════════════════════════════════════════════════
#  主渲染函数
# ══════════════════════════════════════════════════════════════════

def question_is_geometry(text: str) -> bool:
    """判断是否为立体几何题目（需要3D图）。"""
    if not text:
        return False
    kw = ['正方体', '长方体', '四棱锥', '三棱锥', '三棱柱', '正四面体',
          '四棱柱', '立方体', '直三棱柱', '直四棱柱', '圆柱', '圆锥']
    return any(k in text for k in kw)


def question_needs_graph(text: str) -> str | None:
    """返回需要的图形类型，或 None。
    
    Returns:
        'cube' | 'cuboid' | 'pyramid4' | 'pyramid3' | 'prism3' | 
        'tetrahedron' | 'cylinder' | 'cone' | None
    """
    if not text:
        return None
    if '正方体' in text or '立方体' in text:
        return 'cube'
    if '长方体' in text:
        return 'cuboid'
    if '四棱锥' in text:
        return 'pyramid4'
    if '正四面体' in text:
        return 'tetrahedron'
    if '三棱锥' in text:
        return 'pyramid3'
    if '三棱柱' in text or '直三棱柱' in text:
        return 'prism3'
    if '圆柱' in text:
        return 'cylinder'
    if '圆锥' in text:
        return 'cone'
    return None


def generate_geometry_graph(question_text: str, title: str | None = None,
                            theme: str = 'dark') -> dict[str, Any] | None:
    """为立体几何题目生成三维示意图。
    
    Args:
        question_text: 题目文本
        title: 图表标题
        theme: 主题 ('dark' 或 'light')
    
    Returns:
        dict with 'image' (base64 png) + 'shape_type', or None
    """
    global _COLORS
    _COLORS = _COLORS_DARK if theme == 'dark' else _COLORS_LIGHT
    
    shape = question_needs_graph(question_text)
    if not shape:
        return None
    
    text = question_text or ''
    
    try:
        # 创建3D坐标轴 - 更大的画布
        fig = plt.figure(figsize=(7, 6.5), facecolor=_COLORS['background'])
        ax = fig.add_subplot(111, projection='3d')
        ax.set_facecolor(_COLORS['background'])
        
        # 根据形状生成顶点
        makers = {
            'cube': _make_cube, 'cuboid': _make_cuboid,
            'pyramid4': _make_pyramid4, 'pyramid3': _make_pyramid3,
            'prism3': _make_prism3, 'tetrahedron': _make_tetrahedron,
            'cylinder': _make_cylinder, 'cone': _make_cone,
        }
        
        shape_data = makers[shape](text, ax)
        
        # 处理特殊形状（圆柱、圆锥）
        if shape in ('cylinder', 'cone'):
            if shape == 'cylinder':
                _draw_cylinder(ax, shape_data['radius'], shape_data['height'])
                vertices = {}
            else:
                _draw_cone(ax, shape_data['radius'], shape_data['height'])
                vertices = {}
        else:
            vertices = shape_data
            
            # 计算特殊点
            special_points = _compute_special_points(vertices, text)
            
            # 获取最佳视角
            view_config = _VIEW_CONFIGS.get(shape, {'elev': 25, 'azim': -50})
            
            # 构建连接关系
            edges = _build_edges(shape, vertices)
            
            # 绘制棱 - 根据可见性选择样式
            for v1, v2, style in edges:
                p1 = vertices.get(v1)
                p2 = vertices.get(v2)
                if p1 is None or p2 is None:
                    continue
                
                # 判断可见性
                visible = _is_edge_visible(v1, v2, shape, 
                                          view_config['elev'], view_config['azim'])
                
                if visible:
                    ls = '-'
                    color = _COLORS['edge']
                    alpha = 1.0
                    linewidth = 2.2
                else:
                    ls = '--'
                    color = _COLORS['dashed']
                    alpha = 0.7
                    linewidth = 1.5
                
                ax.plot([p1[0], p2[0]], [p1[1], p2[1]], [p1[2], p2[2]],
                       color=color, linewidth=linewidth, alpha=alpha, linestyle=ls)
            
            # 标注顶点 - 使用预定义的偏移方向，确保位置正确
            all_verts = {**vertices, **special_points}
            main_labels = {'A', 'B', 'C', 'D', 'P', 'A1', 'B1', 'C1', 'D1',
                          'E', 'F', 'G', 'H', 'M', 'N', 'O'}
            # Unicode 下标版本只在没有 ASCII 版本时才显示
            unicode_labels = {'A₁', 'B₁', 'C₁', 'D₁'}
            for ul in unicode_labels:
                ascii_version = ul.replace('₁', '1').replace('₂', '2').replace('₃', '3')
                if ascii_version not in all_verts:
                    main_labels.add(ul)
            
            # 获取预定义的标签偏移
            label_offsets = _get_label_offsets(shape)
            
            # 计算几何体大小，用于缩放偏移量
            if all_verts:
                all_positions = np.array(list(all_verts.values()))
                geom_size = np.max(np.linalg.norm(all_positions - np.mean(all_positions, axis=0), axis=1))
                scale = geom_size / 1.5  # 基于标准大小(约1.5)缩放
            else:
                scale = 1.0
            
            for name, pos in all_verts.items():
                if name in main_labels:
                    label = _safe_label(name)
                    # 获取预定义的偏移量，如果没有则使用默认值
                    if name in label_offsets:
                        dx, dy, dz = label_offsets[name]
                        dx *= scale
                        dy *= scale
                        dz *= scale
                    else:
                        # 特殊点（如中点）：默认向上偏移
                        dx, dy, dz = 0, 0.12 * scale, 0
                    
                    ax.text(pos[0] + dx, pos[1] + dy, pos[2] + dz,
                           label, fontsize=10, color=_COLORS['label'],
                           ha='center', va='center')
            
            # 绘制特殊点（高亮）
            for name, pos in special_points.items():
                ax.scatter(pos[0], pos[1], pos[2], c=_COLORS['point'], 
                          s=70, zorder=10, edgecolors='white', linewidths=0.5)
            
            # 绘制面填充
            if shape in ('cube', 'cuboid'):
                _draw_face(ax, vertices, ['A', 'B', 'C', 'D'], _COLORS['face_bottom'], 0.2)
            elif shape == 'pyramid4':
                _draw_face(ax, vertices, ['A', 'B', 'C', 'D'], _COLORS['face_bottom'], 0.25)
            elif shape in ('pyramid3', 'tetrahedron'):
                _draw_face(ax, vertices, ['A', 'B', 'C'], _COLORS['face_bottom'], 0.25)
            elif shape == 'prism3':
                _draw_face(ax, vertices, ['A', 'B', 'C'], _COLORS['face_bottom'], 0.25)
                _draw_face(ax, vertices, ['A1', 'B1', 'C1'], _COLORS['face_side'], 0.15)
            
            # 设置视角
            ax.view_init(elev=view_config['elev'], azim=view_config['azim'])
            
            # 等比例轴 - 增加边距确保标签不被截断
            if vertices:
                # 计算顶点范围
                min_x = min(p[0] for p in vertices.values())
                max_x = max(p[0] for p in vertices.values())
                min_y = min(p[1] for p in vertices.values())
                max_y = max(p[1] for p in vertices.values())
                min_z = min(p[2] for p in vertices.values())
                max_z = max(p[2] for p in vertices.values())
                
                # 计算范围和中心
                range_x = max_x - min_x
                range_y = max_y - min_y
                range_z = max_z - min_z
                max_range = max(range_x, range_y, range_z) / 2.0
                
                mid_x = (max_x + min_x) / 2
                mid_y = (max_y + min_y) / 2
                mid_z = (max_z + min_z) / 2
                
                # 增加 25% 的边距给标签
                margin = max_range * 0.25
                
                ax.set_xlim(mid_x - max_range - margin, mid_x + max_range + margin)
                ax.set_ylim(mid_y - max_range - margin, mid_y + max_range + margin)
                ax.set_zlim(mid_z - max_range - margin, mid_z + max_range + margin)
        
        # 隐藏坐标轴
        ax.set_xticklabels([])
        ax.set_yticklabels([])
        ax.set_zticklabels([])
        ax.grid(False)
        ax.xaxis.pane.set_visible(False)
        ax.yaxis.pane.set_visible(False)
        ax.zaxis.pane.set_visible(False)
        ax.xaxis.pane.set_edgecolor('none')
        ax.yaxis.pane.set_edgecolor('none')
        ax.zaxis.pane.set_edgecolor('none')
        
        if title:
            ax.set_title(title, fontsize=13, color=_COLORS['label'], 
                        y=0.98, fontweight='medium')
        
        plt.subplots_adjust(left=0.08, right=0.92, top=0.92, bottom=0.08)
        
        # 高清输出
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=200, bbox_inches='tight',
                    facecolor=_COLORS['background'], edgecolor='none')
        plt.close(fig)
        buf.seek(0)
        
        return {
            'success': True,
            'image': base64.b64encode(buf.read()).decode('utf-8'),
            'shape_type': shape,
        }
    except Exception as e:
        plt.close('all')
        return {'success': False, 'error': str(e), 'shape_type': shape}


def _build_edges(shape: str, vertices: dict) -> list[tuple[str, str, str]]:
    """构建棱列表。"""
    if shape in ('cube', 'cuboid'):
        bot = ['A', 'B', 'C', 'D']
        top = ['A1', 'B1', 'C1', 'D1']
        edges = []
        for i in range(4):
            edges.append((bot[i], bot[(i+1) % 4], 'solid'))
            edges.append((top[i], top[(i+1) % 4], 'solid'))
        for k, v in zip(bot, top):
            edges.append((k, v, 'solid'))
        return edges
    
    if shape == 'pyramid4':
        edges = [('A', 'B', 'solid'), ('B', 'C', 'solid'),
                ('C', 'D', 'solid'), ('D', 'A', 'solid')]
        for v in ['A', 'B', 'C', 'D']:
            edges.append((v, 'P', 'solid'))
        return edges
    
    if shape in ('pyramid3', 'tetrahedron'):
        edges = [('A', 'B', 'solid'), ('B', 'C', 'solid'),
                ('C', 'A', 'solid')]
        for v in ['A', 'B', 'C']:
            edges.append((v, 'P', 'solid'))
        return edges
    
    if shape == 'prism3':
        bot = ['A', 'B', 'C']
        top = ['A1', 'B1', 'C1']
        edges = [('A', 'B', 'solid'), ('B', 'C', 'solid'), ('C', 'A', 'solid')]
        edges += [('A1', 'B1', 'solid'), ('B1', 'C1', 'solid'), ('C1', 'A1', 'solid')]
        for k, v in zip(bot, top):
            edges.append((k, v, 'solid'))
        return edges
    
    return []


def _draw_face(ax, vertices, keys, color, alpha):
    """绘制半透明面。"""
    pts = []
    for k in keys:
        if k in vertices:
            pts.append(vertices[k])
    if len(pts) >= 3:
        poly = Poly3DCollection([pts], alpha=alpha, facecolor=color, edgecolor='none')
        ax.add_collection3d(poly)


def generate_geometry_answer_graph(question_text: str) -> dict[str, Any] | None:
    """答题后生成几何图（同 generate_geometry_graph，带标题）。"""
    shape = question_needs_graph(question_text)
    if not shape:
        return None
    shape_names = {'cube': '正方体', 'cuboid': '长方体', 
                   'pyramid4': '四棱锥', 'pyramid3': '三棱锥', 
                   'prism3': '三棱柱', 'tetrahedron': '正四面体',
                   'cylinder': '圆柱', 'cone': '圆锥'}
    return generate_geometry_graph(question_text, shape_names.get(shape, '立体图'))
