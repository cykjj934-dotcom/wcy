"""为函数类题目自动生成图像。"""

from __future__ import annotations

import re
import base64
import io
from typing import Any

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sympy import sympify, Symbol, lambdify

plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Hiragino Sans GB', 'Arial Unicode MS', 'STHeiti', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['font.weight'] = 'normal'

# 匹配 f(x)=... 或 y=... 形式的函数表达式，支持 LaTeX
_FX_RE = re.compile(r'(?:f\s*\(\s*x\s*\)|y)\s*=\s*(.+?)(?:[，。,;；\n]|\s+(?:在|的|处|$)|$)')
# 匹配导数题: f'(x)=... 或 求曲线 y=e^x 的切线
_CURVE_RE = re.compile(r'(?:曲线|函数)\s*(?:y|f\s*\(\s*x\s*\))\s*=\s*(.+?)(?:\s+(?:在|的|处)|[，。,;；\n]|$)')
# 匹配圆: x^2+y^2=... 
_CIRCLE_RE = re.compile(r'x\^?2\s*\+\s*y\^?2\s*=\s*(.+?)(?:[，,;\n]|$)')
# 匹配有括号的函数: f(x) 或 y = expr
_ANY_FN_RE = re.compile(r'(?:f\(x\)|y)\s*=\s*(.+?)(?:[，。,;；\n]|\s+(?:在|的|处|$)|$)')


def _find_expr(text: str) -> str | None:
    """从题目文本中提取函数表达式。"""
    text = (text or "").strip()
    # 去掉 LaTeX 定界符和常用 LaTeX 命令
    clean = text.replace("$", "")
    # 移除 LaTeX 间距/格式命令
    clean = re.sub(r'\\[!;,\s]', '', clean)
    # 函数名前缀反斜杠去掉
    clean = re.sub(r'\\(sin|cos|tan|lg|log|ln|exp|sqrt|abs|max|min|lim|csc|sec|cot)(?![a-zA-Z])', r'\1', clean)
    # \left, \right 去掉
    clean = clean.replace('\\left', '').replace('\\right', '')
    # \frac{a}{b} → (a)/(b), \tfrac{a}{b} → (a)/(b), \dfrac{a}{b} → (a)/(b)
    clean = re.sub(r'\\frac\{([^}]+)\}\{([^}]+)\}', r'(\1)/(\2)', clean)
    clean = re.sub(r'\\tfrac\{([^}]+)\}\{([^}]+)\}', r'(\1)/(\2)', clean)
    clean = re.sub(r'\\dfrac\{([^}]+)\}\{([^}]+)\}', r'(\1)/(\2)', clean)
    # 清理多余的 {}（在 latex 命令已处理后）
    clean = clean.replace('{', '').replace('}', '')
    # 再去掉剩余的 backslash
    clean = clean.replace('\\', '')
    
    for pat in [_FX_RE, _CURVE_RE, _ANY_FN_RE]:
        m = pat.search(clean)
        if m:
            expr = m.group(1).strip()
            # 清理常见后缀
            expr = re.sub(r'\s*(?:的|求|极值|单调.*|奇偶.*|定义域|值域|图像|图象|切线.*|最小正周期.*|单调递增区间).*$', '', expr)
            expr = expr.rstrip('，,。;；')
            if expr and len(expr) >= 1:
                return expr
    return None


def _sympy_to_numpy(expr_str: str):
    """把表达式字符串转为 numpy 兼容函数。"""
    import sympy as sp
    s = expr_str
    # 去掉所有 backslash (LaTeX 命令)
    s = s.replace('\\', '')
    s = re.sub(r'\\[!;,\s]', '', s)
    # lg → log, \lg → log
    s = re.sub(r'\\?lg\(', 'log(', s)
    s = re.sub(r'\\?ln\(', 'log(', s)
    # ^ 幂运算符 → **
    s = re.sub(r'(?<=\w)\^(?=\w|\()', '**', s)
    # 隐式乘法: 2x → 2*x
    s = re.sub(r'(\d)([a-zA-Z\(])', r'\1*\2', s)
    s = re.sub(r'\(\)', '', s)
    s = s.replace(')(', ')*(')
    # e 作为欧拉数: e^x → exp(x)
    if 'e**' in s or 'e^' in s:
        s = re.sub(r'e\*\*([\w\(]+)', r'exp(\1)', s)
    try:
        x = Symbol('x')
        expr = sp.sympify(s, locals={'e': sp.E, 'pi': sp.pi, 'E': sp.E, 'Pi': sp.pi, 'PI': sp.pi})
        return lambdify(x, expr, 'numpy')
    except Exception:
        try:
            x = Symbol('x')
            expr = sp.sympify(expr_str.replace('\\', ''), locals={'e': sp.E, 'pi': sp.pi})
            return lambdify(x, expr, 'numpy')
        except Exception:
            return None


def question_has_graph(text: str) -> bool:
    """判断题目是否适合生成函数图像。"""
    if not text:
        return False
    # 函数类题型关键词
    fn_keywords = ['f(x)', '函数', '曲线', 'y=', '奇偶', '单调', '极值', '切线',
                   '图像', '图象', '定义域', '值域', '周期', '对称', 'sin', 'cos', 'tan',
                   'lg', 'ln', 'log', 'e^x', 'x^2', 'x^3', 'sqrt', '|x|']
    return any(kw in text for kw in fn_keywords)


def generate_question_graph(question_text: str, title: str | None = None) -> dict[str, Any] | None:
    """为题目生成函数图像。
    
    Args:
        question_text: 题目文本
        title: 图表标题
    
    Returns:
        dict with 'image' (base64 png), or None if no expression found
    """
    expr_str = _find_expr(question_text)
    if not expr_str:
        return None
    
    fn = _sympy_to_numpy(expr_str)
    if fn is None:
        return None
    
    try:
        # 智能选择 x 范围
        if any(k in expr_str.lower().replace(' ', '') for k in ['sin', 'cos', 'tan']):
            x_range = (-2 * np.pi, 2 * np.pi)
        elif any(k in expr_str.lower() for k in ['lg', 'ln', 'log']):
            x_range = (0.01, 10)
        elif any(k in expr_str for k in ['e^', 'exp']):
            x_range = (-3, 3)
        elif 'sqrt' in expr_str.lower():
            x_range = (0, 10)
        elif '1/x' in expr_str.replace(' ', '') or '1/(x' in expr_str.replace(' ', ''):
            x_range = (-5, 5)
        else:
            x_range = (-5, 5)

        x_min, x_max = x_range
        x_vals = np.linspace(x_min, x_max, 1200)

        # ── 深色主题配色 ──────────────────────────────
        BG_DARK  = '#111318'  # 网页卡片背景
        BG_PANEL = '#161b22'  # 网页凸起卡片背景
        CLR_MAIN = '#4f9ef8'
        CLR_AXIS = '#4a5568'
        CLR_GRID = '#1e2535'
        CLR_TEXT = '#e2e8f0'
        CLR_TICK = '#718096'

        fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=130, facecolor=BG_DARK)
        ax.set_facecolor(BG_PANEL)

        # 处理分段/除零: 遮蔽 NaN/inf
        with np.errstate(all='ignore'):
            y_vals = fn(x_vals)

        # 在间断点处拆分线段
        mask = np.isfinite(y_vals)

        # 动态 y 轴范围（裁剪极端值）
        valid_y = y_vals[mask]
        if len(valid_y) > 0:
            y_med = np.median(valid_y)
            y_std = np.std(valid_y) + 1e-9
            y_lo = max(float(valid_y.min()), y_med - 6 * y_std)
            y_hi = min(float(valid_y.max()), y_med + 6 * y_std)
            margin = (y_hi - y_lo) * 0.12 + 0.3
            ax.set_ylim(y_lo - margin, y_hi + margin)

        if np.any(mask):
            segments = []
            start = None
            for i in range(len(mask)):
                if mask[i]:
                    if start is None:
                        start = i
                else:
                    if start is not None:
                        segments.append((start, i))
                        start = None
            if start is not None:
                segments.append((start, len(mask)))

            seg_colors = ['#4f9ef8', '#f472b6', '#34d399', '#f59e0b', '#a78bfa']
            for idx, (s, e) in enumerate(segments):
                c = seg_colors[idx % len(seg_colors)]
                xs, ys = x_vals[s:e], y_vals[s:e]
                ax.plot(xs, ys, linewidth=2.2, color=c, solid_capstyle='round')
                if idx == 0 and len(xs) > 2:
                    ax.fill_between(xs, ys, alpha=0.08, color=CLR_MAIN)
        else:
            ax.plot(x_vals, y_vals, linewidth=2.2, color=CLR_MAIN)

        # 坐标轴
        ax.axhline(y=0, color=CLR_AXIS, linewidth=1.0, alpha=0.8, zorder=3)
        ax.axvline(x=0, color=CLR_AXIS, linewidth=1.0, alpha=0.8, zorder=3)

        # 网格
        ax.grid(True, color=CLR_GRID, linewidth=0.8, linestyle='-', alpha=1.0)
        ax.set_axisbelow(True)

        # 去边框
        for spine in ax.spines.values():
            spine.set_visible(False)

        # 刻度
        ax.tick_params(colors=CLR_TICK, labelsize=9, length=4, width=0.8)

        # 标题
        label_expr = expr_str.replace('**', '^')
        if title:
            ax.set_title(title, fontsize=13, color=CLR_TEXT, pad=10)
        else:
            ax.set_title(f'$y = {label_expr}$', fontsize=13,
                         color=CLR_TEXT, pad=10)

        ax.set_xlabel('x', fontsize=10, color=CLR_TEXT)
        ax.set_ylabel('y', fontsize=10, color=CLR_TEXT, rotation=0, labelpad=12)

        fig.tight_layout(pad=1.4)

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=130, bbox_inches='tight',
                    facecolor=BG_DARK, edgecolor='none')
        plt.close(fig)
        buf.seek(0)
        img_b64 = base64.b64encode(buf.read()).decode('utf-8')

        return {
            "success": True,
            "image": img_b64,
            "expression": expr_str,
            "x_range": [float(x_min), float(x_max)],
        }
    except Exception as e:
        return {"success": False, "error": str(e), "expression": expr_str}


def generate_answer_graph(question_text: str, standard_answer: str) -> dict[str, Any] | None:
    """答完题后生成函数图像（用于反馈区展示）。
    
    优先从标准答案提取表达式，回退到题目文本。
    """
    # 先尝试从答案提取
    expr = _find_expr(standard_answer)
    if expr:
        return generate_question_graph(standard_answer, title=f"函数图像 ($y = {expr}$)")
    
    # 回退到题目
    return generate_question_graph(question_text)

