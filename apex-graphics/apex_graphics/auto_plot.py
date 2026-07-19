"""题目配图自动识别与生成。

架构（v6 重写）：**一次识别，两路输出**。

- :func:`recognize` 把题目文本解析成一组带真实参数的结构化图元
  （圆/椭圆/双曲线/抛物线/直线/点/向量/多边形/函数/分段/极坐标/参数方程/分布/隐函数）；
- :func:`auto_plot` 据此渲染 matplotlib 静态图（打印/导出/兜底）；
- :func:`figure_json_for` 据此产出前端 apex-plot.js 交互引擎的 JSON 规格。

识别前先做 :func:`normalize_math_text` 归一化——LaTeX（\\frac/\\sqrt/^{}）、
Unicode 上标（x²）、全角符号一律折算成 ASCII 表达式，这是覆盖率的真正来源：
题库内容是 KaTeX/LaTeX 重度混排，裸正则永远只能碰到少数手写 ASCII 的题。

**只在能画出与题目数据一致的图时才生成**。立体几何、无坐标的一般图形只能画
"通用示意图"甚至编造数据，错图比无图更害人，一律返回 None（走 AI 结构化
规格管线或管理员上传）。
"""

from __future__ import annotations

import re
from typing import Any

from apex_math.exceptions import ParseError
from apex_math.parser import parse_expression

from .function_plot import (
    plot_function, plot_implicit, plot_parametric, plot_piecewise, plot_polar,
)
from .geometry_plot import (
    _annotate_label, _new_axes,
    plot_circle, plot_ellipse, plot_hyperbola, plot_line, plot_parabola,
    plot_vectors,
)
from .models import PlotResult
from .stats_plot import plot_binomial_distribution, plot_normal_distribution

# ══════════════════════════════════════════════════════════════════
# 文本归一化
# ══════════════════════════════════════════════════════════════════

_FW_MAP = str.maketrans({
    "，": ",", "（": "(", "）": ")", "：": ":", "；": ";", "＝": "=",
    "＋": "+", "－": "-", "×": "*", "÷": "/", "．": ".",
    "０": "0", "１": "1", "２": "2", "３": "3", "４": "4",
    "５": "5", "６": "6", "７": "7", "８": "8", "９": "9",
    "²": "^2", "³": "^3", "⁴": "^4",
    "−": "-", "–": "-", "≤": "<=", "≥": ">=",
    "θ": "theta", "ρ": "rho", "π": "pi",
})

_FRAC_RE = re.compile(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")


def normalize_math_text(text: str) -> str:
    """把 LaTeX / Unicode / 全角混排的题目文本折算成 ASCII 数学文本。

    幂等：对已归一化的文本再跑一遍结果不变。
    """
    s = (text or "").translate(_FW_MAP)
    s = re.sub(r"\$+", " ", s)                       # $/$$ 公式定界符
    s = re.sub(r"\\left\b|\\right\b", "", s)
    s = re.sub(r"\\[,;!:]|\\quad\b|\\qquad\b|\\ ", " ", s)
    for _ in range(3):                               # \frac 可嵌套，最内层先展开
        s2 = _FRAC_RE.sub(r"((\1)/(\2))", s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\cdot\b|\\times\b", "*", s)
    s = re.sub(r"\\div\b", "/", s)
    s = re.sub(r"\\geq?\b", ">=", s)
    s = re.sub(r"\\leq?\b", "<=", s)
    s = re.sub(r"\\(sin|cos|tan|cot|sec|csc|ln|log|lg|exp|pi|theta|rho|infty|vec)\b", r"\1", s)
    s = re.sub(r"\^\s*\{([^{}]+)\}", r"^(\1)", s)    # x^{2k} → x^(2k)
    # 参数与函数名粘连（题库常见丢反斜杠：alnx = a\ln x）→ a*lnx
    s = re.sub(r"\b([abckm])(ln|lg|sin|cos|tan)(?=[a-zA-Z0-9(])", r"\1*\2", s)
    # lnx / ln 2x → ln(2x)（对数无括号的惯用写法）
    s = re.sub(r"(?<![a-zA-Z])(ln|lg)\s*(?!\()([a-zA-Z0-9]+)", r"\1(\2)", s)
    # cos theta / 2costheta → cos(theta)：函数名前不能用 \b（数字后无词边界）
    s = re.sub(r"(?<![a-zA-Z])(sin|cos|tan|cot)\s*(theta|rho|[xt])\b", r"\1(\2)", s)
    return s


# ══════════════════════════════════════════════════════════════════
# 识别用正则
# ══════════════════════════════════════════════════════════════════

_NUM = r"\d+(?:\.\d+)?"
# 判断是否含中文（含中文的整段文本不作为裸表达式解析）
_CJK_RE = re.compile(r"[一-鿿]")

# 圆锥曲线的"二次项/分母"单元：x^2/4、((x^2))/((4))、(x-1)^2/9、分母支持 a^2 与分数
# 括号数量用 \(* / \)* 宽松匹配——\frac 展开后会产生多层嵌套括号
_QTERM = (
    rf"\(*\s*(?:\(\s*([xy])\s*([+-])\s*({_NUM})\s*\)|([xy]))\s*\^\s*2\s*\)*"
    rf"\s*/\s*\(*\s*({_NUM})(\s*\^\s*2)?(?:\s*/\s*({_NUM}))?\s*\)*"
)
# 椭圆/双曲线统一形：QTERM ± QTERM = 1（7+1+7 组）
_CONIC_PAIR_RE = re.compile(rf"{_QTERM}\s*([+-])\s*{_QTERM}\s*=\s*1")

# 圆：标准/平移形（x 或 (x±h) 均可），x^2 + y^2 = r^2
_CS_X = rf"(?:\(\s*x\s*([+-])\s*({_NUM})\s*\)|x)\s*\^\s*2"
_CS_Y = rf"(?:\(\s*y\s*([+-])\s*({_NUM})\s*\)|y)\s*\^\s*2"
_CIRCLE_STD_RE = re.compile(rf"{_CS_X}\s*\+\s*{_CS_Y}\s*=\s*({_NUM})")
# 兼容旧测试导入：原点圆专用形
_CIRCLE_RE = re.compile(rf"x\s*\^?\s*2\s*\+\s*y\s*\^?\s*2\s*=\s*({_NUM})")
# 圆：展开形 x^2+y^2+Dx+Ey+F=0（Dx/Ey/F 顺序可乱、可缺省）
_CIRCLE_EXPANDED_RE = re.compile(
    rf"x\s*\^\s*2\s*\+\s*y\s*\^\s*2\s*((?:[+-]\s*(?:{_NUM})?\s*[xy]\s*)*)"
    rf"([+-]\s*{_NUM})?\s*=\s*0"
)
_LINEAR_TERM_RE = re.compile(rf"([+-])\s*({_NUM})?\s*([xy])")

# 抛物线：y^2 = ±2px / x^2 = ±2py（系数可负、可缺省=1）
_PARABOLA_Y2_RE = re.compile(rf"y\s*\^\s*2\s*=\s*([+-]?)\s*({_NUM})?\s*\*?\s*x(?![a-zA-Z^(])")
_PARABOLA_X2_RE = re.compile(rf"x\s*\^\s*2\s*=\s*([+-]?)\s*({_NUM})?\s*\*?\s*y(?![a-zA-Z^(])")

# 直线（须有"直线"关键词门禁，防误匹配函数题）
_FRAC_NUM = rf"{_NUM}(?:\s*/\s*{_NUM})?"
_LINE_KB_RE = re.compile(
    rf"y\s*=\s*([+-]?\s*(?:{_FRAC_NUM})?)\s*\*?\s*x(?!\s*[\^a-zA-Z(])"
    rf"\s*([+-]\s*{_FRAC_NUM})?"
)
_LINE_GENERAL_RE = re.compile(
    rf"([+-]?\s*(?:{_NUM})?)\s*x\s*([+-]\s*(?:{_NUM})?)\s*y\s*([+-]\s*{_NUM})?\s*=\s*(-?{_NUM})"
)
_LINE_VERTICAL_RE = re.compile(rf"直线[^。；，,;]{{0,12}}?x\s*=\s*(-?{_NUM})(?![.\d])")

# 具名点 A(1,2)；向量 a=(1,2)
_POINT_RE = re.compile(rf"\b([A-Z])\s*\(\s*(-?{_NUM})\s*,\s*(-?{_NUM})\s*\)")
_VECTOR_RE = re.compile(rf"\b([a-su-wz])\s*=\s*\(\s*(-?{_NUM})\s*,\s*(-?{_NUM})\s*\)")
_POLYGON_NAME_RE = re.compile(r"(?:三角形|△)\s*([A-Z]{3})\b|(?:四边形|平行四边形|梯形|矩形|正方形|菱形)\s*([A-Z]{4})\b")

# 函数表达式：f(x)=… / y=…（支持任意单字母函数名）
_FUNC_RE = re.compile(
    r"(?:[a-zA-Z]\s*\(\s*x\s*\)|y)\s*=\s*"
    r"([0-9A-Za-z_^+\-*/().\[\]√\s]+)"
)
# 分段函数
_PIECEWISE_KW_RE = re.compile(r"分段函数|分段表达|\\begin\{cases\}|当.+时.+当.+时")
_CASES_RE = re.compile(r"\\begin\{cases\}(.*?)\\end\{cases\}", re.S)
_DANG_RE = re.compile(r"当\s*([0-9a-zx<>=. +-]{1,24}?)\s*时\s*,?\s*(?:[a-zA-Z]\(x\)|y)?\s*=?\s*([0-9a-z^+\-*/(). ]{1,40})")

# 极坐标 / 参数方程
_POLAR_RE = re.compile(rf"rho\s*=\s*([0-9a-z^+\-*/(). ]+)")
_PARAM_XY_RE = re.compile(
    r"x\s*=\s*([0-9a-z^+\-*/(). ]+?)\s*[,;]\s*y\s*=\s*([0-9a-z^+\-*/(). ]+)"
)

# 概率分布：N(μ,σ²) / B(n,p)（关键词门禁防止匹配到点名 N/B）
_NORMAL_RE = re.compile(rf"N\s*\(\s*(-?{_NUM})\s*,\s*({_NUM})(\s*\^\s*2)?\s*\)")
_BINOMIAL_RE = re.compile(rf"B\s*\(\s*(\d+)\s*,\s*({_NUM}(?:\s*/\s*{_NUM})?)\s*\)")

# 隐函数（"曲线"门禁）
_IMPLICIT_EQ_RE = re.compile(r"([0-9xy^+\-*/(). ]{3,}?)=([0-9xy^+\-*/(). ]{1,})")


def _num(s: str | None, default: float = 0.0) -> float:
    """解析可能带符号/空格/分数的数字串；空串返回 default。"""
    s = (s or "").replace(" ", "")
    if s in ("", "+"):
        return default
    if s == "-":
        return -default
    if "/" in s:
        a, b = s.split("/", 1)
        return float(a) / float(b)
    return float(s)


def _qterm(g: tuple) -> tuple[str, float, float] | None:
    """解析 _QTERM 的 7 个捕获组 → (变量, 平移量h, 分母值den)。

    平移量按 (x-h)^2 惯例返回 h（正则捕获的是 ±h 的符号与绝对值）。
    """
    var_shift, sign, shift, var_plain, den_base, den_sq, den_frac = g
    var = var_shift or var_plain
    if not var:
        return None
    h = 0.0
    if var_shift:
        h = -float(shift) if sign == "+" else float(shift)  # (x+2)² → h=-2
    den = float(den_base)
    if den_sq:
        den = den * den
    elif den_frac:
        den = den / float(den_frac)
    if den <= 0:
        return None
    return var, h, den


# ══════════════════════════════════════════════════════════════════
# 识别器：文本 → 结构化图元列表
# ══════════════════════════════════════════════════════════════════

def recognize(text: str) -> list[dict[str, Any]]:
    """识别题目文本中所有可精确绘制的图元。

    返回图元 dict 列表（空列表 = 无可画内容）。各图元 schema 与前端
    apex-plot.js 引擎、:func:`figure_json_for` 共用。
    """
    raw = text or ""
    s = normalize_math_text(raw)
    shapes: list[dict[str, Any]] = []

    # ── 概率分布（关键词门禁；N/B 极易与点名撞车）──
    if "正态" in raw:
        m = _NORMAL_RE.search(s)
        if m:
            mu = float(m.group(1))
            # 第二组参数按中文教材约定表示方差 σ²：无 ^2 后缀直接开方；有 ^2 后缀取底数为 σ
            sigma = float(m.group(2)) if m.group(3) else float(m.group(2)) ** 0.5
            if sigma > 0:
                return [{"type": "normal_dist", "mu": mu, "sigma": sigma}]
    if "二项分布" in raw:
        m = _BINOMIAL_RE.search(s)
        if m:
            n, p = int(m.group(1)), _num(m.group(2))
            if 1 <= n <= 60 and 0 < p < 1:
                return [{"type": "binomial_dist", "n": n, "p": p}]

    # ── 极坐标 ──
    if "极坐标" in raw or "rho" in s:
        m = _POLAR_RE.search(s)
        if m:
            expr = _try_parse(m.group(1), allowed={"theta"})
            if expr is not None:
                return [{"type": "polar", "expr": _expr_js(expr), "label": f"ρ={m.group(1).strip()}"}]

    # ── 参数方程 ──
    if "参数方程" in raw:
        m = _PARAM_XY_RE.search(s)
        if m:
            ex = _try_parse(m.group(1), allowed={"t", "theta"})
            ey = _try_parse(m.group(2), allowed={"t", "theta"})
            if ex is not None and ey is not None and (ex.free_symbols or ey.free_symbols):
                trig = any(fn in (m.group(1) + m.group(2)) for fn in ("sin", "cos"))
                t_max = 6.2832 if trig else 3.0
                t_min = 0.0 if trig else -3.0
                return [{"type": "parametric", "x": _expr_js(ex), "y": _expr_js(ey),
                         "tMin": t_min, "tMax": t_max,
                         "label": f"x={m.group(1).strip()}, y={m.group(2).strip()}"}]

    # ── 解析几何图元（可多个共存：圆+直线、椭圆+点…）──
    spans: list[tuple[int, int]] = []   # 已消费的文本区间，防止子串重复匹配

    def _claim(m: re.Match) -> bool:
        for lo, hi in spans:
            if m.start() < hi and m.end() > lo:
                return False
        spans.append((m.start(), m.end()))
        return True

    # 椭圆 / 双曲线（QTERM ± QTERM = 1）
    for m in _CONIC_PAIR_RE.finditer(s):
        t1, t2 = _qterm(m.groups()[0:7]), _qterm(m.groups()[8:15])
        sign = m.group(8)
        if not t1 or not t2 or t1[0] == t2[0] or not _claim(m):
            continue
        terms = {t1[0]: t1, t2[0]: t2}
        xv, yv = terms["x"], terms["y"]
        cx, cy = xv[1], yv[1]
        if sign == "+":
            a, b = xv[2] ** 0.5, yv[2] ** 0.5
            shapes.append({"type": "ellipse", "cx": cx, "cy": cy, "a": a, "b": b,
                           "label": m.group(0).replace(" ", "")})
        else:
            # 减号在前项还是后项决定实轴方向：x²/a²−y²/b²=1 或 y²/a²−x²/b²=1
            first_var = t1[0]
            if first_var == "x":
                a, b, orient = xv[2] ** 0.5, yv[2] ** 0.5, "horizontal"
            else:
                a, b, orient = yv[2] ** 0.5, xv[2] ** 0.5, "vertical"
            shapes.append({"type": "hyperbola", "cx": cx, "cy": cy, "a": a, "b": b,
                           "orientation": orient, "label": m.group(0).replace(" ", "")})

    # 圆（标准/平移形）
    for m in _CIRCLE_STD_RE.finditer(s):
        if not _claim(m):
            continue
        sx, hx, sy, hy, r2 = m.group(1), m.group(2), m.group(3), m.group(4), float(m.group(5))
        if r2 <= 0:
            continue
        cx = (-float(hx) if sx == "+" else float(hx)) if hx else 0.0
        cy = (-float(hy) if sy == "+" else float(hy)) if hy else 0.0
        shapes.append({"type": "circle", "cx": cx, "cy": cy, "r": r2 ** 0.5,
                       "label": m.group(0).replace(" ", "")})

    # 圆（展开形，配方）
    for m in _CIRCLE_EXPANDED_RE.finditer(s):
        if not _claim(m):
            continue
        d = e = 0.0
        for t in _LINEAR_TERM_RE.finditer(m.group(1) or ""):
            coef = _num(t.group(1) + (t.group(2) or ""), default=1.0)
            if t.group(3) == "x":
                d = coef
            else:
                e = coef
        f_val = _num(m.group(2), 0.0)
        cx, cy = -d / 2, -e / 2
        r2 = cx * cx + cy * cy - f_val
        if r2 > 0:
            shapes.append({"type": "circle", "cx": cx, "cy": cy, "r": r2 ** 0.5,
                           "label": m.group(0).replace(" ", "")})

    # 抛物线
    for m in _PARABOLA_Y2_RE.finditer(s):
        if not _claim(m):
            continue
        coeff = _num(m.group(1) + (m.group(2) or ""), default=1.0)
        if coeff:
            shapes.append({"type": "parabola", "p": coeff / 2, "orientation": "horizontal",
                           "vx": 0.0, "vy": 0.0, "label": m.group(0).replace(" ", "")})
    for m in _PARABOLA_X2_RE.finditer(s):
        if not _claim(m):
            continue
        coeff = _num(m.group(1) + (m.group(2) or ""), default=1.0)
        if coeff:
            shapes.append({"type": "parabola", "p": coeff / 2, "orientation": "vertical",
                           "vx": 0.0, "vy": 0.0, "label": m.group(0).replace(" ", "")})

    conics = len(shapes)

    # 直线（"直线"关键词门禁；y=kx+b 形不受展开圆干扰，一般形须无二次项才敢开）
    if "直线" in raw:
        for m in _LINE_KB_RE.finditer(s):
            if not _claim(m):
                continue
            k = _num(m.group(1), default=1.0)
            b = _num(m.group(2), default=0.0)
            shapes.append({"type": "line", "a": k, "b": -1.0, "c": b,
                           "label": m.group(0).replace(" ", "")})
        m = _LINE_VERTICAL_RE.search(s)
        if m:
            shapes.append({"type": "line", "a": 1.0, "b": 0.0, "c": -float(m.group(1)),
                           "label": f"x={m.group(1)}"})
        if "^" not in s:
            for m in _LINE_GENERAL_RE.finditer(s):
                if not _claim(m):
                    continue
                a = _num(m.group(1), default=1.0)
                b = _num(m.group(2), default=1.0)
                c = _num(m.group(3), 0.0) - float(m.group(4))
                if a or b:
                    shapes.append({"type": "line", "a": a, "b": b, "c": c,
                                   "label": m.group(0).replace(" ", "")})

    # 具名点：只有当已有曲线图元时才作为"图上的点"加入（孤立点不成图）
    if shapes and conics + len(shapes) > 0:
        seen_pts = set()
        for m in _POINT_RE.finditer(s):
            name = m.group(1)
            if name in seen_pts:
                continue
            seen_pts.add(name)
            shapes.append({"type": "point", "x": float(m.group(2)), "y": float(m.group(3)),
                           "label": name})
        if shapes:
            return shapes

    if shapes:
        return shapes

    # ── 向量（"向量"关键词 + a=(1,2) 形）──
    if "向量" in raw or "vec" in s:
        vecs = []
        seen_v = set()
        for m in _VECTOR_RE.finditer(s):
            name = m.group(1)
            if name in ("e",) or name in seen_v:   # e 是自然常数，跳过
                continue
            seen_v.add(name)
            vecs.append({"type": "vector", "x": float(m.group(2)), "y": float(m.group(3)),
                         "label": name})
        if vecs:
            return vecs

    # ── 三角形/四边形（具名顶点坐标）──
    poly = _recognize_polygon(raw, s)
    if poly:
        return [poly]

    # ── 分段函数（须先于普通函数：f(x)= 开头的分段定义会被函数正则截胡）──
    if _PIECEWISE_KW_RE.search(raw) or _CASES_RE.search(raw):
        pieces = _recognize_piecewise(raw, s)
        if len(pieces) >= 2:
            return [{"type": "piecewise", "pieces": pieces}]

    # ── 显式函数 f(x)=… / y=…（可多个；允许 a/b/c/k/m 参数 → 前端自动滑块）──
    funcs = []
    seen_expr = set()
    for m in _FUNC_RE.finditer(s):
        cand = m.group(1).strip().rstrip("=,;:")
        expr = _try_parse(cand, allowed={"x", "a", "b", "c", "k", "m"})
        if expr is None or not expr.free_symbols:
            continue
        names = {str(f) for f in expr.free_symbols}
        if "x" not in names:
            continue
        js = _expr_js(expr)
        if js in seen_expr:
            continue
        seen_expr.add(js)
        params = sorted(names - {"x"})
        sh = {"type": "function", "expr": js, "label": f"y={cand}", "sym_expr": expr}
        if params:
            sh["params"] = params   # 含参函数：交互引擎出滑块，静态图不画
        funcs.append(sh)
        if len(funcs) >= 3:
            break
    if funcs:
        return funcs

    # ── 隐函数（"曲线"门禁 + 同时含 x、y 的方程）──
    if "曲线" in raw:
        for m in _IMPLICIT_EQ_RE.finditer(s):
            lhs, rhs = m.group(1).strip(), m.group(2).strip()
            if "x" not in lhs + rhs or "y" not in lhs + rhs:
                continue
            el = _try_parse(lhs, allowed={"x", "y"})
            er = _try_parse(rhs, allowed={"x", "y"})
            if el is None or er is None:
                continue
            diff = el - er
            names = {str(f) for f in diff.free_symbols}
            if names == {"x", "y"}:
                return [{"type": "implicit", "expr": str(diff),
                         "label": m.group(0).replace(" ", "")}]

    # ── 整段文本本身就是一个表达式（含中文的散文不尝试）──
    if raw.strip() and not _CJK_RE.search(raw):
        expr = _try_parse(s.strip(), allowed={"x"})
        if expr is not None:
            return [{"type": "function", "expr": _expr_js(expr), "label": s.strip(),
                     "sym_expr": expr}]
    return []


def _balance_parens(s: str) -> str:
    """从右侧修剪直到括号平衡——正则截取常把后文的左括号一起带进来。"""
    s = s.strip()
    while s and s.count("(") != s.count(")"):
        s = s[:-1].rstrip()
    return s


def _try_parse(cand: str, *, allowed: set[str]):
    """解析表达式并校验自由变量 ⊆ allowed；失败返回 None。"""
    import sympy as sp

    cand = _balance_parens(cand)
    if not cand or len(cand) > 80:
        return None
    try:
        expr = parse_expression(cand)
        # 解析器把 e 当普通符号（e^x → Symbol('e')**x），按自然常数处理
        expr = expr.subs(sp.Symbol("e"), sp.E)
    except (ParseError, Exception):
        return None
    names = {str(f) for f in expr.free_symbols}
    if not names <= allowed:
        return None
    return expr


def _expr_js(expr) -> str:
    """SymPy 表达式 → 前端引擎可求值的字符串（^ 幂、显式乘号）。"""
    return str(expr).replace("**", "^")


def _recognize_polygon(raw: str, s: str) -> dict[str, Any] | None:
    """三角形/四边形：多边形名给出顶点顺序，坐标从 A(1,2) 提取。"""
    if not re.search(r"三角形|△|四边形|平行四边形|梯形|矩形|正方形|菱形", raw):
        return None
    coords: dict[str, tuple[float, float]] = {}
    for m in _POINT_RE.finditer(s):
        coords.setdefault(m.group(1), (float(m.group(2)), float(m.group(3))))
    if len(coords) < 3:
        return None
    chain: list[str] | None = None
    m = _POLYGON_NAME_RE.search(s)
    if m:
        name_seq = m.group(1) or m.group(2)
        if all(ch in coords for ch in name_seq):
            chain = list(name_seq)
    if chain is None:
        # 无名或名字缺坐标：按出现顺序取 3（三角形）/4（四边形）个点
        want = 3 if re.search(r"三角形|△", raw) else 4
        if len(coords) < want:
            return None
        chain = list(coords)[:want]
    pts = [list(coords[ch]) for ch in chain]
    return {"type": "polygon", "pts": pts, "labels": chain}


def _recognize_piecewise(raw: str, s: str) -> list[dict[str, str]]:
    """从 LaTeX cases 块或"当…时"句式提取分段定义。"""
    pieces: list[dict[str, str]] = []
    m = _CASES_RE.search(raw)  # cases 环境在原文里找（归一化不动 \begin）
    if m:
        # 必须先按原文的 \\ 拆行再归一化——归一化会把 "\ " 清洗掉，破坏行分隔符
        for raw_row in re.split(r"\\\\", m.group(1)):
            row = normalize_math_text(raw_row)
            parts = [p.strip() for p in re.split(r"[,&]", row) if p.strip()]
            if len(parts) < 2:
                continue
            expr = _try_parse(parts[0], allowed={"x"})
            cond = _canon_cond(" ".join(parts[1:]))
            if expr is not None and cond:
                pieces.append({"expr": _expr_js(expr), "cond": cond})
    if len(pieces) < 2:
        pieces = []
        for cm in _DANG_RE.finditer(s):
            cond = _canon_cond(cm.group(1))
            expr = _try_parse(cm.group(2).strip().rstrip(",.;"), allowed={"x"})
            if cond and expr is not None:
                pieces.append({"expr": _expr_js(expr), "cond": cond})
    return pieces


def _canon_cond(cond: str) -> str | None:
    """把条件串规范成 plot_piecewise 认识的形式："x < 0" / "0 <= x < 2"。"""
    c = cond.replace(" ", "")
    m = re.match(rf"^(-?{_NUM})(<=?)x(<=?)(-?{_NUM})$", c)
    if m:
        return f"{m.group(1)} {m.group(2)} x {m.group(3)} {m.group(4)}"
    m = re.match(rf"^x(<=?|>=?)(-?{_NUM})$", c)
    if m:
        return f"x {m.group(1)} {m.group(2)}"
    m = re.match(rf"^(-?{_NUM})(<=?|>=?)x$", c)
    if m:  # 3 < x → x > 3
        flip = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
        return f"x {flip[m.group(2)]} {m.group(1)}"
    return None


# ══════════════════════════════════════════════════════════════════
# 静态渲染（matplotlib）
# ══════════════════════════════════════════════════════════════════

def auto_plot(text: str) -> PlotResult | None:
    """根据题目文本自动生成静态配图；无法精确识别时返回 None。"""
    shapes = recognize(text)
    if not shapes:
        return None
    kind = shapes[0]["type"]

    try:
        if kind in ("circle", "ellipse", "hyperbola", "parabola", "line", "point"):
            analytic = [sh for sh in shapes if sh["type"] in
                        ("circle", "ellipse", "hyperbola", "parabola", "line", "point")]
            curves = [sh for sh in analytic if sh["type"] != "point"]
            if len(curves) == 1 and len(analytic) == 1:
                return _plot_single_analytic(curves[0])
            return _plot_combined(analytic)
        if kind == "function":
            drawable = [sh for sh in shapes if not sh.get("params")]
            if not drawable:
                return None   # 含参函数没有唯一曲线，只做前端交互（参数滑块）
            if len(drawable) == 1:
                sh = drawable[0]
                return plot_function(sh["sym_expr"], title=sh["label"])
            from .function_plot import plot_functions
            return plot_functions([sh["sym_expr"] for sh in drawable],
                                  labels=[sh["label"] for sh in drawable])
        if kind == "piecewise":
            return plot_piecewise([(p["expr"].replace("^", "**"), p["cond"])
                                   for p in shapes[0]["pieces"]],
                                  x_range=_piecewise_range(shapes[0]["pieces"]),
                                  title="分段函数")
        if kind == "polar":
            return plot_polar(shapes[0]["expr"].replace("^", "**"), title=shapes[0]["label"])
        if kind == "parametric":
            sh = shapes[0]
            return plot_parametric(sh["x"].replace("^", "**"), sh["y"].replace("^", "**"),
                                   t_range=(sh["tMin"], sh["tMax"]), title=sh["label"])
        if kind == "vector":
            return plot_vectors([(sh["x"], sh["y"]) for sh in shapes],
                                labels=[sh["label"] for sh in shapes], title="平面向量")
        if kind == "polygon":
            from .spec_plot import plot_spec
            sh = shapes[0]
            pts = {lbl: p for lbl, p in zip(sh["labels"], sh["pts"])}
            chain = sh["labels"]
            edges = [[chain[i], chain[(i + 1) % len(chain)]] for i in range(len(chain))]
            return plot_spec({"kind": "plane", "points": pts, "edges": edges})
        if kind == "normal_dist":
            return plot_normal_distribution(shapes[0]["mu"], shapes[0]["sigma"])
        if kind == "binomial_dist":
            return plot_binomial_distribution(shapes[0]["n"], shapes[0]["p"])
        if kind == "implicit":
            return plot_implicit(shapes[0]["expr"], title=shapes[0]["label"])
    except Exception:
        return None
    return None


def _plot_single_analytic(sh: dict[str, Any]) -> PlotResult:
    """单个解析几何图元 → 带完整装饰（焦点/准线/离心率）的专业图。"""
    t = sh["type"]
    if t == "circle":
        return plot_circle((sh["cx"], sh["cy"]), sh["r"], title="圆配图")
    if t == "ellipse":
        return plot_ellipse(sh["a"], sh["b"], center=(sh["cx"], sh["cy"]), title="椭圆配图")
    if t == "hyperbola":
        return plot_hyperbola(sh["a"], sh["b"], center=(sh["cx"], sh["cy"]),
                              orientation=sh["orientation"], title="双曲线配图")
    if t == "parabola":
        return plot_parabola(sh["p"], horizontal=sh["orientation"] == "horizontal",
                             vertex=(sh["vx"], sh["vy"]), title="抛物线配图")
    # line
    a, b, c = sh["a"], sh["b"], sh["c"]
    if abs(b) > 1e-12:
        return plot_line(slope=-a / b, intercept=-c / b, title=f"直线 {sh.get('label', '')}")
    x0 = -c / a
    return plot_line(points=[(x0, -5.0), (x0, 5.0)], title=f"直线 x={x0:g}")


def _shape_bounds(sh: dict[str, Any]) -> tuple[float, float, float, float] | None:
    """图元的紧包围盒 (xmin, xmax, ymin, ymax)；直线返回 None（随视野延伸）。"""
    t = sh["type"]
    if t == "circle":
        return (sh["cx"] - sh["r"], sh["cx"] + sh["r"], sh["cy"] - sh["r"], sh["cy"] + sh["r"])
    if t == "ellipse":
        return (sh["cx"] - sh["a"], sh["cx"] + sh["a"], sh["cy"] - sh["b"], sh["cy"] + sh["b"])
    if t == "hyperbola":
        a, b = sh["a"], sh["b"]
        if sh["orientation"] == "horizontal":
            return (sh["cx"] - 2.2 * a, sh["cx"] + 2.2 * a, sh["cy"] - 2.0 * b, sh["cy"] + 2.0 * b)
        return (sh["cx"] - 2.0 * b, sh["cx"] + 2.0 * b, sh["cy"] - 2.2 * a, sh["cy"] + 2.2 * a)
    if t == "parabola":
        span = max(4.0, 4 * abs(sh["p"]))
        if sh["orientation"] == "horizontal":
            x_far = sh["vx"] + (span if sh["p"] > 0 else -span)
            return (min(sh["vx"], x_far), max(sh["vx"], x_far), sh["vy"] - span, sh["vy"] + span)
        y_far = sh["vy"] + (span if sh["p"] > 0 else -span)
        return (sh["vx"] - span, sh["vx"] + span, min(sh["vy"], y_far), max(sh["vy"], y_far))
    if t == "point":
        return (sh["x"] - 1, sh["x"] + 1, sh["y"] - 1, sh["y"] + 1)
    return None


def _combined_view(shapes: list[dict[str, Any]]) -> tuple[float, float, float, float]:
    xs_lo, xs_hi, ys_lo, ys_hi = [], [], [], []
    for sh in shapes:
        bb = _shape_bounds(sh)
        if bb:
            xs_lo.append(bb[0]); xs_hi.append(bb[1]); ys_lo.append(bb[2]); ys_hi.append(bb[3])
    if not xs_lo:
        return (-6.0, 6.0, -6.0, 6.0)
    x0, x1, y0, y1 = min(xs_lo), max(xs_hi), min(ys_lo), max(ys_hi)
    pad = max(x1 - x0, y1 - y0, 2.0) * 0.25
    return (x0 - pad, x1 + pad, y0 - pad, y1 + pad)


def _plot_combined(shapes: list[dict[str, Any]]) -> PlotResult:
    """多图元同轴渲染（圆+直线、椭圆+点等位置关系题）。"""
    import numpy as np

    from ._backend import get_apex_color, get_curve_color

    fig, ax = _new_axes("配图", dark=True, dpi=200)
    x0, x1, y0, y1 = _combined_view(shapes)
    ci = 0
    for sh in shapes:
        t = sh["type"]
        if t == "point":
            ax.scatter([sh["x"]], [sh["y"]], color=get_apex_color("highlight"),
                       s=70, zorder=10, edgecolors="white", linewidth=1.0)
            _annotate_label(ax, (sh["x"], sh["y"]),
                            f"{sh['label']}({sh['x']:g},{sh['y']:g})")
            continue
        color = get_curve_color(ci)
        ci += 1
        label = sh.get("label", "")
        if t == "circle":
            th = np.linspace(0, 2 * np.pi, 360)
            ax.plot(sh["cx"] + sh["r"] * np.cos(th), sh["cy"] + sh["r"] * np.sin(th),
                    color=color, linewidth=2.4, zorder=3, label=label)
            ax.scatter([sh["cx"]], [sh["cy"]], color=color, s=28, zorder=9)
        elif t == "ellipse":
            th = np.linspace(0, 2 * np.pi, 360)
            ax.plot(sh["cx"] + sh["a"] * np.cos(th), sh["cy"] + sh["b"] * np.sin(th),
                    color=color, linewidth=2.4, zorder=3, label=label)
        elif t == "hyperbola":
            tt = np.linspace(-2.2, 2.2, 300)
            for sgn in (1.0, -1.0):
                u = sgn * sh["a"] * np.cosh(tt)
                v = sh["b"] * np.sinh(tt)
                if sh["orientation"] == "horizontal":
                    ax.plot(sh["cx"] + u, sh["cy"] + v, color=color, linewidth=2.4,
                            zorder=3, label=label if sgn > 0 else None)
                else:
                    ax.plot(sh["cx"] + v, sh["cy"] + u, color=color, linewidth=2.4,
                            zorder=3, label=label if sgn > 0 else None)
        elif t == "parabola":
            tt = np.linspace(-6, 6, 400)
            if sh["orientation"] == "horizontal":
                ax.plot(sh["vx"] + tt**2 / (2 * sh["p"]), sh["vy"] + tt,
                        color=color, linewidth=2.4, zorder=3, label=label)
            else:
                ax.plot(sh["vx"] + tt, sh["vy"] + tt**2 / (2 * sh["p"]),
                        color=color, linewidth=2.4, zorder=3, label=label)
        elif t == "line":
            a, b, c = sh["a"], sh["b"], sh["c"]
            if abs(b) > 1e-12:
                xs = np.array([x0, x1])
                ax.plot(xs, (-a * xs - c) / b, color=color, linewidth=2.2,
                        zorder=4, label=label)
            else:
                ax.axvline(-c / a, color=color, linewidth=2.2, zorder=4)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    handles, _labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(loc="upper right", fontsize=9, framealpha=0.85)
    fig.tight_layout()
    return PlotResult(fig, [], "配图",
                      {"type": "combined", "shapes": [sh["type"] for sh in shapes]})


def _piecewise_range(pieces: list[dict[str, str]]) -> tuple[float, float]:
    nums: list[float] = []
    for p in pieces:
        nums.extend(float(v) for v in re.findall(rf"-?{_NUM}", p["cond"]))
    if not nums:
        return (-6.0, 6.0)
    lo, hi = min(nums), max(nums)
    return (lo - 4.0, hi + 4.0)


# ══════════════════════════════════════════════════════════════════
# 前端交互 JSON
# ══════════════════════════════════════════════════════════════════

# 前端 apex-plot.js 引擎能实时渲染的图元类型（隐函数/统计分布仍走静态图）
_INTERACTIVE_TYPES = frozenset({
    "circle", "ellipse", "hyperbola", "parabola", "line", "point",
    "function", "piecewise", "polar", "parametric", "vector", "polygon",
})


def figure_json_for(text: str, *, include_key_points: bool = True) -> dict[str, Any] | None:
    """识别题目文本 → 前端交互式图形引擎的 JSON 规格；不可交互绘制时返回 None。

    include_key_points=False 用于题卡内嵌场景：零点/极值是算出来的答案，
    直接标在图上会泄题（如"求 f(x) 的极小值"）。
    """
    shapes = [sh for sh in recognize(text) if sh["type"] in _INTERACTIVE_TYPES]
    if not shapes:
        return None

    out_shapes: list[dict[str, Any]] = []
    key_points: list[dict[str, Any]] = []
    aspect_equal = True
    x_range: tuple[float, float] | None = None
    y_range: tuple[float, float] | None = None

    for sh in shapes:
        sh = dict(sh)
        sym_expr = sh.pop("sym_expr", None)
        out_shapes.append(sh)
        if sh["type"] == "function":
            aspect_equal = False
            if include_key_points and sym_expr is not None and not sh.get("params"):
                key_points.extend(_function_key_points(sym_expr))
        elif sh["type"] == "piecewise":
            aspect_equal = False

    kinds = {sh["type"] for sh in out_shapes}
    if kinds & {"circle", "ellipse", "hyperbola", "parabola", "point", "line"}:
        x0, x1, y0, y1 = _combined_view(out_shapes)
        x_range, y_range = (x0, x1), (y0, y1)
    elif kinds == {"vector"}:
        m = max(max(abs(sh["x"]), abs(sh["y"])) for sh in out_shapes) + 1
        x_range, y_range = (-m, m), (-m, m)
    elif kinds == {"polygon"}:
        pts = out_shapes[0]["pts"]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        pad = max(max(xs) - min(xs), max(ys) - min(ys), 2) * 0.3
        x_range = (min(xs) - pad, max(xs) + pad)
        y_range = (min(ys) - pad, max(ys) + pad)
    elif kinds & {"function", "piecewise"}:
        if key_points:
            xs = [kp["x"] for kp in key_points]
            span = max(max(xs) - min(xs), 4.0)
            x_range = (min(xs) - span * 0.5, max(xs) + span * 0.5)
        else:
            x_range = (-6.0, 6.0)

    return {
        "v": 1,
        "aspectEqual": aspect_equal,
        "xRange": list(x_range) if x_range else [-6.0, 6.0],
        "yRange": list(y_range) if y_range else None,
        "shapes": out_shapes,
        "keyPoints": key_points[:8],
    }


def _function_key_points(expr) -> list[dict[str, Any]]:
    """函数关键点（零点/极值/截距），供交互图标注；失败静默返回空。"""
    try:
        from .utils import find_key_points, main_symbol
        sym = main_symbol(expr)
        pts = find_key_points(expr, sym, -10, 10, find_inflection=False)
        return [{"x": float(p.x), "y": float(p.y), "label": p.label} for p in pts[:8]]
    except Exception:
        return []


# ══════════════════════════════════════════════════════════════════
# 兼容层
# ══════════════════════════════════════════════════════════════════

def extract_function_expr(text: str) -> str | None:
    """从文本中提取函数表达式的右端（``f(x)=`` 或 ``y=`` 之后）。"""
    m = _FUNC_RE.search(text or "")
    if not m:
        return None
    return m.group(1).strip()


def can_auto_plot(text: str) -> bool:
    """快速判断文本是否可生成**数据一致**的图形（静态或前端交互）。

    比 auto_plot 略宽：含参函数（f(x)=x²-2ax+1）没有唯一静态曲线、
    auto_plot 返回 None，但前端交互引擎可用参数滑块呈现。
    """
    return bool(recognize(text))
