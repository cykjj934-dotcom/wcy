"""表达式解析器：把 LaTeX / 文本数学表达式解析为 SymPy 表达式。

不依赖 antlr（``sympy.parsing.latex`` 需要额外原生依赖），而是用一套实用的
LaTeX→SymPy 字符串翻译规则覆盖高中数学常见写法（\\frac、\\sqrt、上下标、
三角函数幂、\\cdot、\\pi 等），再交给 ``parse_expr`` 解析。
"""

from __future__ import annotations

import re
from tokenize import TokenError

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .exceptions import ParseError

_TRANSFORMS = standard_transformations + (convert_xor, implicit_multiplication_application)

# 这些名字在 SymPy 的全局命名空间里被绑定为特殊对象（Big-O 阶、单例注册表、
# 数值求值函数、有理数集合、Beta/Gamma 特殊函数……），而在高中数学里它们几乎
# 总是普通变量/几何点/角：S=面积/前n项和、O=原点/圆心、N/Q=几何点、beta/gamma=角。
# 不拦截的话 ``parse_expr("S")`` 之类会直接抛 TypeError/AttributeError（崩溃），
# 或把它们悄悄当成特殊对象算出错误结果——对判对错的软件这是最危险的失败。
# 故强制把它们解析为普通符号。E/I/pi/oo 保留其数学常量含义。
_AS_SYMBOL = ("S", "N", "O", "Q", "beta", "gamma", "zeta")

# parse_expr 时注入的额外函数/常量。
# 注意：``e`` **不**映射为欧拉数 sp.E——高中 ``e`` 绝大多数是椭圆/双曲线的离心率
# （普通符号），若当欧拉数则 ``e^2=1-b^2/a^2`` 会被误算。自然指数请写 ``\exp(x)``。
_LOCAL_DICT = {
    "log10": sp.Function("log10"),  # 占位，下面 _finalize 会替换为 log(x,10)
    "lg": sp.Function("log10"),
    "real_root": sp.real_root,  # \sqrt[奇数]{负数} 的实根
    "e": sp.Symbol("e"),  # 离心率，普通符号，不转欧拉数
    **{name: sp.Symbol(name) for name in _AS_SYMBOL},
}

# 需要去掉反斜杠的函数名（翻译为 SymPy 同名函数）。
_FUNC_NAMES = [
    "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
    "sin", "cos", "tan", "cot", "sec", "csc", "exp",
]

# LaTeX 间距命令。
_SPACING = ["\\,", "\\;", "\\:", "\\!", "\\quad", "\\qquad", "\\ "]


def _read_brace_group(s: str, i: int) -> tuple[str, int]:
    """从 ``s[i] == '{'`` 起读取一个平衡花括号组，返回 ``(内容, 结束后下标)``。"""
    assert s[i] == "{"
    depth = 0
    start = i
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start + 1 : i], i + 1
        i += 1
    raise ParseError(f"LaTeX 花括号不匹配：{s!r}。修复建议：检查 {{ }} 是否成对。")


def _convert_command_two_args(s: str, command: str, template: str) -> str:
    """把形如 ``\\frac{A}{B}`` 的命令转换为 ``template.format(A, B)``，支持嵌套。"""
    out = []
    i = 0
    n = len(s)
    clen = len(command)
    while i < n:
        if s.startswith(command, i):
            j = i + clen
            while j < n and s[j] == " ":
                j += 1
            if j < n and s[j] == "{":
                a, j = _read_brace_group(s, j)
                while j < n and s[j] == " ":
                    j += 1
                if j < n and s[j] == "{":
                    b, j = _read_brace_group(s, j)
                    a_conv = _convert_command_two_args(a, command, template)
                    b_conv = _convert_command_two_args(b, command, template)
                    out.append(template.format(a_conv, b_conv))
                    i = j
                    continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _is_odd_integer(text: str) -> bool:
    """判断根次字符串是否为奇数整数字面量（如 "3"、"-5"）。"""
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        return False
    return value % 2 == 1


def _convert_sqrt(s: str) -> str:
    """转换 ``\\sqrt[n]{A}`` 与 ``\\sqrt{A}``。

    奇次根号下的常数（如 ``\\sqrt[3]{-8}``）取**实根**（-2），而非 SymPy 默认的
    复数主根（``2*(-1)**(1/3)``）——高中实数范围内 ∛(-8)=-2。仅在被开方数为纯
    常数时启用实根，含变量时保持主根写法以免引入 Piecewise 干扰符号化简。
    """
    out = []
    i = 0
    n = len(s)
    while i < n:
        if s.startswith("\\sqrt", i):
            j = i + len("\\sqrt")
            root = None
            if j < n and s[j] == "[":  # 可选根次
                end = s.find("]", j)
                if end != -1:
                    root = s[j + 1 : end]
                    j = end + 1
            while j < n and s[j] == " ":
                j += 1
            if j < n and s[j] == "{":
                content, j = _read_brace_group(s, j)
                content = _convert_sqrt(content)
                if root:
                    is_numeric = not re.search(r"[A-Za-z]", content)
                    if _is_odd_integer(root) and is_numeric:
                        out.append(f"real_root(({content}),({root}))")
                    else:
                        out.append(f"(({content})**(1/({root})))")
                else:
                    out.append(f"sqrt({content})")
                i = j
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _read_paren_group(s: str, i: int) -> tuple[str, int]:
    """从 ``s[i] == '('`` 起读取一个平衡圆括号组，返回 ``(含括号内容, 结束后下标)``。"""
    assert s[i] == "("
    depth = 0
    start = i
    while i < len(s):
        if s[i] == "(":
            depth += 1
        elif s[i] == ")":
            depth -= 1
            if depth == 0:
                return s[start : i + 1], i + 1
        i += 1
    return s[start:], len(s)


def _read_atom(s: str, j: int) -> tuple[str, int]:
    """读取一个原子参数：``(...)`` / ``{...}`` / 连续字母数字（含小数点）。"""
    n = len(s)
    while j < n and s[j] == " ":
        j += 1
    if j < n and s[j] == "{":
        return _read_brace_group(s, j)
    if j < n and s[j] == "(":
        return _read_paren_group(s, j)
    k = j
    while k < n and (s[k].isalnum() or s[k] == "."):
        k += 1
    return s[j:k], k


def _convert_log_base(s: str) -> str:
    """把 ``\\log_{b}(x)`` / ``\\log_b x`` / ``log_2 8`` 转换为 ``log((x),(b))``。

    高中对数函数核心写法。同时支持带反斜杠的 LaTeX 写法和纯文本写法。
    不处理底数时旧实现会得到 ``8*log_2`` 之类的乱码。
    """
    out = []
    i = 0
    n = len(s)
    # 同时支持 \log_（LaTeX）和 log_（纯文本）两种写法
    commands = ["\\log_", "log_"]
    while i < n:
        matched = False
        for cmd in commands:
            if s.startswith(cmd, i):
                # 确保 log_ 前面不是字母（避免匹配到类似 "blog_" 的情况）
                if cmd == "log_" and i > 0 and s[i-1].isalpha():
                    continue
                base, j = _read_atom(s, i + len(cmd))
                arg, j = _read_atom(s, j)
                if base and arg:
                    out.append(f"log(({_convert_log_base(arg)}),({_convert_log_base(base)}))")
                    i = j
                    matched = True
                    break
        if matched:
            continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _convert_trig_powers(s: str) -> str:
    """把 ``\\sin^2 x`` / ``\\sin^{2}(x)`` 转换为 ``(sin(x))**2``，``\\sin^{-1}`` → asin。"""
    funcs = "sin|cos|tan|cot|sec|csc"
    # \sin^{-1} x -> asin(x)
    s = re.sub(rf"\\({funcs})\s*\^\s*{{?-1}}?\s*", r"a\1 ", s)
    # \sin^{n} {arg} 或 \sin^n arg(单 token)
    pattern = re.compile(
        rf"\\({funcs})\s*\^\s*(?:{{(\d+)}}|(\d+))\s*"
        r"(\([^()]*\)|\{[^{}]*\}|[A-Za-z0-9\\]+)"
    )

    def repl(m: re.Match[str]) -> str:
        fn, n1, n2, arg = m.group(1), m.group(2), m.group(3), m.group(4)
        power = n1 or n2
        arg = arg.strip("{}")
        return f"({fn}({arg}))**{power}"

    return pattern.sub(repl, s)


def latex_to_sympy_str(latex: str) -> str:
    """把 LaTeX 字符串翻译为 ``parse_expr`` 可解析的字符串。

    Args:
        latex: LaTeX 或普通数学文本。

    Returns:
        翻译后的字符串。

    Examples:
        >>> latex_to_sympy_str(r"\\frac{1}{2}x^2")
        '((1)/(2))x**2'
    """
    s = latex.strip()
    s = s.replace("＝", "=").replace("（", "(").replace("）", ")")
    for sp_cmd in _SPACING:
        s = s.replace(sp_cmd, " ")
    s = s.replace("\\left", "").replace("\\right", "")
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")

    # 包装命令：\mathrm{...} \operatorname{...} \text{...} -> 内容
    for wrapper in ("\\mathrm", "\\operatorname", "\\text", "\\mathbf", "\\mathit"):
        s = _convert_command_one_arg(s, wrapper)

    s = _convert_command_two_args(s, "\\frac", "(({0})/({1}))")
    s = _convert_sqrt(s)
    s = _convert_trig_powers(s)

    # 绝对值 |...| -> Abs(...)
    s = s.replace("\\lvert", "|").replace("\\rvert", "|")
    s = re.sub(r"\|([^|]+)\|", r"Abs(\1)", s)

    # 带底数的对数 \log_b x -> log(x, b)（须在通用 \log -> log 之前）
    s = _convert_log_base(s)
    # 对数：\ln -> log（自然），\lg -> log10，\log -> log
    s = s.replace("\\ln", "log").replace("\\lg", "log10").replace("\\log", "log")

    # 去掉函数名前的反斜杠
    for fn in _FUNC_NAMES:
        s = s.replace("\\" + fn, fn)

    # 运算符与常量
    s = s.replace("\\cdot", "*").replace("\\times", "*").replace("\\div", "/")
    s = s.replace("\\pi", "pi").replace("\\infty", "oo")
    s = s.replace("\\le", "<=").replace("\\ge", ">=").replace("\\neq", "!=")

    # lambda 是 Python 保留字，无法作为符号解析；改用 SymPy 惯例拼写 lamda。
    # 须在剥离反斜杠之前处理，否则 3\lambda 会粘成 3lambda 失去词边界。
    s = s.replace("\\lambda", "lamda").replace("\\Lambda", "Lamda")

    # 剩余希腊字母等：\alpha -> alpha（作为符号）
    s = re.sub(r"\\([A-Za-z]+)", r"\1", s)

    # 剩余花括号 -> 圆括号（处理上标 x^{2} -> x^(2)）
    s = s.replace("{", "(").replace("}", ")")
    return s.strip()


def _convert_command_one_arg(s: str, command: str) -> str:
    """把 ``\\mathrm{X}`` 之类一参命令替换为其内容 ``X``。"""
    out = []
    i = 0
    n = len(s)
    clen = len(command)
    while i < n:
        if s.startswith(command, i):
            j = i + clen
            while j < n and s[j] == " ":
                j += 1
            if j < n and s[j] == "{":
                content, j = _read_brace_group(s, j)
                out.append(_convert_command_one_arg(content, command))
                i = j
                continue
        out.append(s[i])
        i += 1
    return "".join(out)


def _finalize(expr: sp.Expr) -> sp.Expr:
    """把占位的 ``log10`` 函数替换为 ``log(x, 10)``。"""
    log10 = sp.Function("log10")
    if expr.has(log10):
        expr = expr.replace(log10, lambda a: sp.log(a, 10))
    return expr


def parse_expression(text: str, *, evaluate: bool = True) -> sp.Expr:
    """把 LaTeX/文本解析为 SymPy 表达式。

    Args:
        text: LaTeX 或普通数学表达式（不含等号）。
        evaluate: 是否在解析时求值化简。

    Returns:
        SymPy 表达式。

    Raises:
        ParseError: 无法解析。

    Examples:
        >>> parse_expression("sin(x)^2 + cos(x)^2")  # doctest: +ELLIPSIS
        sin(x)**2 + cos(x)**2
        >>> parse_expression(r"\\frac{x^2-1}{x-1}")  # doctest: +ELLIPSIS
        (x**2 - 1)/(x - 1)
    """
    if text is None or not str(text).strip():
        raise ParseError("表达式为空。修复建议：传入非空的数学表达式。")
    translated = latex_to_sympy_str(str(text))
    try:
        expr = parse_expr(
            translated,
            transformations=_TRANSFORMS,
            local_dict=_LOCAL_DICT,
            evaluate=evaluate,
        )
        expr = _finalize(expr)
    except (SyntaxError, TokenError, TypeError, ValueError, AttributeError, KeyError) as exc:
        raise ParseError(
            f"无法解析表达式：{text!r}（翻译为 {translated!r}）。\n"
            f"原因：{exc}\n修复建议：检查 LaTeX 语法，或改用更标准的写法。"
        ) from exc
    # parse_expr 可能返回元组/列表/集合（如 "(1,2)" 坐标点）等非表达式对象，
    # 直接交给下游会触发 .has()/算术异常；统一拦成干净的 ParseError。
    if not isinstance(expr, sp.Expr):
        raise ParseError(
            f"无法解析为单个数学表达式：{text!r}（翻译为 {translated!r}，"
            f"得到 {type(expr).__name__}）。\n修复建议：逐项分别输入，或检查是否含逗号/关系符。"
        )
    return expr


def split_relation(text: str) -> tuple[str, str, str]:
    """把含关系符的式子拆为 ``(左, 关系符, 右)``。

    支持 ``=, <=, >=, <, >``。未找到关系符时关系符返回空串、右侧为空。
    """
    normalized = latex_to_sympy_str(str(text))
    for op in ("<=", ">=", "=", "<", ">"):
        idx = _find_top_level(normalized, op)
        if idx != -1:
            return normalized[:idx], op, normalized[idx + len(op) :]
    return normalized, "", ""


def _find_top_level(s: str, op: str) -> int:
    """在括号深度为 0 处查找运算符 op，返回下标，找不到返回 -1。"""
    depth = 0
    i = 0
    while i < len(s):
        c = s[i]
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0 and s.startswith(op, i):
            # '=' 不应匹配 '<=' '>=' '==' 的一部分
            if op == "=" and (s[i - 1 : i] in "<>=!" or s[i + 1 : i + 2] == "="):
                i += 1
                continue
            return i
        i += 1
    return -1


def parse_equation(text: str) -> sp.Eq:
    """把等式文本解析为 SymPy ``Eq``。

    Args:
        text: 含等号的等式，如 ``"x^2 - 1 = 0"``。

    Returns:
        ``sympy.Eq`` 对象。

    Raises:
        ParseError: 不含等号或无法解析。
    """
    left, op, right = split_relation(text)
    if op != "=" or not right.strip():
        raise ParseError(
            f"不是合法等式（未找到顶层等号）：{text!r}。修复建议：确保形如 'lhs = rhs'。"
        )
    return sp.Eq(parse_expression(left), parse_expression(right))


def free_symbols(text: str) -> set[sp.Symbol]:
    """返回表达式中的自由符号集合。"""
    return parse_expression(text).free_symbols
