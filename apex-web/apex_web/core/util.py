"""通用安全调用工具。"""

from __future__ import annotations

import re
from typing import Callable, TypeVar

T = TypeVar("T")


def safe_call(fn: Callable[[], T], default: T) -> T:
    """安全调用，异常时返回默认值。"""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return default


_FENCE_RE = re.compile(r"^\s*```(?:[a-zA-Z]+)?\s*\n?(.*?)\n?```\s*$", re.DOTALL)

# ── LaTeX 数据修复（治 AI 出题/导入产生的坏公式，避免整题公式"乱码"回退原文）──
_SUP_MAP = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6",
            "⁷": "7", "⁸": "8", "⁹": "9", "ⁿ": "n", "⁺": "+", "⁻": "-", "ⁱ": "i"}
_SUB_MAP = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6",
            "₇": "7", "₈": "8", "₉": "9", "ₙ": "n", "ₖ": "k"}
_SUP_CLASS = "".join(_SUP_MAP)
_SUB_CLASS = "".join(_SUB_MAP)
# 命令后紧贴字母（\cdota_n → \cdot a_n）——常见 AI 漏空格 bug，会让 \cdota 变未定义命令。
#
# ⚠️ 这里**不能**用「命令名交替 + 后跟字母」的朴素正则：Python 正则是
# 先匹配优先而非最长优先，短命令会咬掉长命令的前缀，反而制造损坏——
# 生产实测被这条规则毁掉的写法（全库 10 处）：
#     \infty → \in fty      \int_0^1 → \in t_0^1
#     \limits → \lim its    \top     → \to p
# 正确判据是：**反斜杠后的整串字母如果本身就是合法命令，就不许拆**。
# 只有当整串不是合法命令、而它的某个前缀是时，才判定为"粘连"并补空格，
# 且前缀取**最长**的那个（\cdots 优先于 \cdot）。
_TEX_COMMANDS: frozenset[str] = frozenset({
    # 二元/关系/集合运算
    "cdot", "cdots", "times", "div", "pm", "mp", "leq", "geq", "neq", "approx",
    "cap", "cup", "subset", "subseteq", "supset", "supseteq", "in", "notin",
    "equiv", "sim", "propto", "perp", "parallel", "angle", "triangle",
    # 箭头
    "to", "top", "bot", "mapsto", "rightarrow", "leftarrow", "leftrightarrow",
    "Rightarrow", "Leftarrow", "Leftrightarrow",
    # 省略号
    "ldots", "dots", "cdots", "vdots", "ddots",
    # 函数与算子
    "sqrt", "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos",
    "arctan", "sinh", "cosh", "tanh", "log", "lg", "ln", "exp", "min", "max",
    "lim", "limits", "liminf", "limsup", "sup", "inf", "sum", "prod", "int",
    "iint", "iiint", "oint", "partial", "nabla", "infty",
    # 常用结构/希腊字母（只列会与上面产生前缀关系的）
    "frac", "dfrac", "tfrac", "binom", "left", "right", "text", "mathbb",
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "theta",
    "lambda", "mu", "pi", "rho", "sigma", "tau", "phi", "varphi", "omega",
    "Delta", "Gamma", "Lambda", "Sigma", "Phi", "Omega",
})
# 允许补空格的"粘连前缀"集合：仅限确实常被 AI 写粘的运算符/函数名。
# 不含 left/right/frac 等——那些后面本就跟花括号，不会粘连字母。
_GLUE_PREFIXES: frozenset[str] = frozenset({
    "cdot", "cdots", "times", "div", "pm", "mp", "leq", "geq", "neq", "approx",
    "cap", "cup", "subset", "subseteq", "supset", "supseteq", "in", "notin",
    "to", "mapsto", "Rightarrow", "Leftrightarrow", "ldots", "dots",
    "sqrt", "sin", "cos", "tan", "log", "ln", "lim", "sum", "prod", "int",
})
_TEX_RUN_RE = re.compile(r"\\([a-zA-Z]+)")


def _split_glued_command(match: re.Match[str]) -> str:
    """把 `\\cdota` 拆成 `\\cdot a`；整串本身是合法命令时原样返回。"""
    run = match.group(1)
    if run in _TEX_COMMANDS:
        return match.group(0)          # \infty / \int / \limits / \top → 不动
    # 取最长的合法粘连前缀（\cdots 优先于 \cdot）
    for end in range(len(run) - 1, 0, -1):
        head = run[:end]
        if head in _GLUE_PREFIXES:
            return f"\\{head} {run[end:]}"
    return match.group(0)
# 集合花括号里混进多余的 $（AI 常把 ${a_n/2$ⁿ} 或 ${a_n/2^{n}$ + 1} 写坏）：
# 合并两段、去掉多余 $、转义集合括号 → $\{…\}$。仅匹配 ${…$…} 这种明确坏结构。
_SET_SPLIT_RE = re.compile(r"\$\{([^$\n]*)\$([^$\n]*)\}")
# "上标漏在公式外"：$…X$ⁿ → $…X^{n}$
_TRAIL_SUP_RE = re.compile(r"\$([^$]+?)\$([" + _SUP_CLASS + r"]+)")
# `a_n+1 =`（`+1` 紧贴下标、随后等号）→ `a_{n+1} =`。
# 判据是 **+1 两侧无空格**：`${a_n + 1}$`（数列平移）与 `b_n - 1 = …`
# （合法方程）都带空格或减号，一律不动。等号前的空格保留原样。
_SUBSCRIPT_RECURRENCE_RE = re.compile(r"([a-zA-Z])_([a-z])\+1(\s*)=")


def _sup_to_latex(chars: str) -> str:
    return "^{" + "".join(_SUP_MAP.get(c, c) for c in chars) + "}"


def sanitize_latex_content(text: str) -> str:
    """修复题库里常见的坏 LaTeX（AI 出题/导入产生），让 KaTeX 能渲染而非回退原文。

    幂等、保守——只改明确可安全修复的：命令后漏空格、上标误落在 ``$`` 外/集合括号外、
    残留的 Unicode 上下标。修不了的（结构性坏）原样返回，交由前端占位兜底。
    """
    s = text or ""
    if not s:
        return s
    # 1) 命令后紧贴字母 → 补空格
    s = _TEX_RUN_RE.sub(_split_glued_command, s)
    # 2) 集合括号里混进多余 $：${a_n/2$ⁿ} 或 ${a_n/2^{n}$ + 1} → $\{a_n/2… + 1\}$
    s = _SET_SPLIT_RE.sub(lambda m: r"$\{" + m.group(1) + m.group(2) + r"\}$", s)
    # 3) 上标误落在公式外：$…2$ⁿ → $…2^{n}$
    s = _TRAIL_SUP_RE.sub(lambda m: "$" + m.group(1) + _sup_to_latex(m.group(2)) + "$", s)
    # 4) 残留的 Unicode 上/下标（公式内）→ LaTeX
    if any(c in s for c in _SUP_MAP):
        s = re.sub("[" + _SUP_CLASS + "]+", lambda m: _sup_to_latex(m.group(0)), s)
    if any(c in s for c in _SUB_MAP):
        s = re.sub("[" + _SUB_CLASS + "]+",
                   lambda m: "_{" + "".join(_SUB_MAP.get(c, c) for c in m.group(0)) + "}", s)
    # 5) 数列递推式下标丢花括号：紧凑形 `a_n+1=` 几乎必是 a_{n+1}=。
    #    右侧的 `S_n+1` 与带空格的 `a_n + 1 =`（可能是合法方程）一律不动。
    #    生产实锤：`$a_n+1=S_n+1$` 渲染成 aₙ+1=Sₙ+1，数学语义整个损毁。
    s = _SUBSCRIPT_RECURRENCE_RE.sub(r"\1_{\2+1}\3=", s)
    return s


def sanitize_math_text(text: str) -> str:
    """清洗 OCR / 模型返回的题目文本，让 KaTeX 能正常渲染。

    只做**非破坏性**处理——绝不删标点、绝不改动公式内容，专治
    "公式转化不成功/标点丢失" 里那些可安全修复的毛刺：
      1. 整体被 ```...``` 代码围栏包裹时剥掉围栏；
      2. 统一换行符，把 3+ 连续空行压成 1 个空行；
      3. `$` 个数为奇数（必有一个孤立符）时，去掉行首紧贴中文的 `$`
         或整体结尾悬空的 `$`，避免整段公式渲染错乱。
    """
    s = (text or "").strip()
    if not s:
        return ""
    m = _FENCE_RE.match(s)
    if m:
        s = m.group(1).strip()
    s = re.sub(r"\n{3,}", "\n\n", s.replace("\r\n", "\n").replace("\r", "\n"))
    # 孤立 $ 修复：只删 $ 本身，不动其它字符
    if s.count("$") % 2 == 1:
        s = re.sub(r"(?m)^\$(?=[一-鿿（(])", "", s)
    if s.count("$") % 2 == 1 and s.endswith("$"):
        s = s[:-1].rstrip()
    return s.strip()
