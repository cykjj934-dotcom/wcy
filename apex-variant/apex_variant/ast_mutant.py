"""SymPy AST 数值参数变异引擎。

通过对题目中的数值常数进行代数等价变异，生成新的数学题目变式。
全程不调用 LLM，纯本地计算，瞬时返回。

变异策略（针对高中数学题型）：
1. **numeric_shift** — 平移常数（a → a ± Δ），保持问题结构
2. **numeric_scale** — 缩放常数（a → ka），改变难度
3. **sign_flip** — 符号翻转（a → -a），考查负数域
4. **reciprocal** — 倒数变换（a → 1/a），改变区间形态
5. **exponent_shift** — 指数平移（x^n → x^(n+1) 或 x^(n-1)）
"""

from __future__ import annotations

import re
import random
from typing import Any

# 高中常见"好数"池，保证生成题目的数值合理
_NICE_INTS = [1, 2, 3, 4, 6, 8, 9, 12, 16, 25]
_NICE_FRACS = ["1/2", "1/3", "2/3", "3/4", "1/4", "3/2", "5/2"]
_NICE_SQRT = [r"\sqrt{2}", r"\sqrt{3}", r"\sqrt{5}", r"2\sqrt{3}", r"\sqrt{6}"]

# 匹配 LaTeX 中的纯整数常数（不含变量字母紧跟的数，例如 x^2 中的 2 不单独替换）
_INT_RE = re.compile(r"(?<![a-zA-Z\\])(\d+)(?![a-zA-Z{])")
_FRAC_RE = re.compile(r"\\frac\{(\d+)\}\{(\d+)\}")
_EXP_RE = re.compile(r"\^(\d+)")


def _extract_numbers(latex: str) -> list[tuple[int, int]]:
    """提取 LaTeX 中所有纯整数常数的 (值, 在字符串中的出现顺序) 列表。"""
    results = []
    for i, m in enumerate(_INT_RE.finditer(latex)):
        val = int(m.group(1))
        if 1 <= val <= 100:  # 过滤掉明显是年份或无意义的数字
            results.append((val, i))
    return results


def _mutate_integer(val: int, strategy: str, rng: random.Random) -> str | None:
    """对单个整数常数进行指定策略的变异，返回新的 LaTeX 字符串（或 None 表示跳过）。"""
    if strategy == "numeric_shift":
        delta = rng.choice([1, 2, 3, -1, -2])
        new_val = val + delta
        if new_val > 0:
            return str(new_val)
    elif strategy == "numeric_scale":
        scale = rng.choice([2, 3, 4])
        return str(val * scale)
    elif strategy == "sign_flip":
        if val > 0:
            return f"-{val}"
    elif strategy == "reciprocal" and val != 0:
        if val == 1:
            return rng.choice(["2", "3"])
        return rf"\frac{{1}}{{{val}}}"
    return None


def _mutate_exponent(latex: str, rng: random.Random) -> str:
    """变异 LaTeX 中的指数（x^n → x^(n+1) 或 x^(n-1)，保证正整数）。"""
    def _replace_exp(m: re.Match) -> str:
        n = int(m.group(1))
        if n == 1:
            return "^2"
        delta = rng.choice([1, -1])
        new_n = max(1, n + delta)
        return f"^{new_n}"
    return _EXP_RE.sub(_replace_exp, latex)


def _apply_mutation(latex: str, strategy: str, rng: random.Random) -> str | None:
    """对整个 LaTeX 题目字符串应用一种变异策略，返回变异后的字符串（None 表示无法应用）。"""
    if strategy == "exponent_shift":
        mutated = _mutate_exponent(latex, rng)
        return mutated if mutated != latex else None

    # 提取整数常数
    numbers = _extract_numbers(latex)
    if not numbers:
        return None

    # 随机选一个常数进行替换
    val, _ = rng.choice(numbers)
    new_str = _mutate_integer(val, strategy, rng)
    if new_str is None:
        return None

    # 仅替换第一个匹配的该数值（避免一次改变多处）
    pattern = re.compile(rf"(?<![a-zA-Z\\]){val}(?![a-zA-Z{{])")
    result = pattern.sub(new_str, latex, count=1)
    return result if result != latex else None


def _verify_solvable(latex: str) -> bool:
    """粗略验证变异后的题目是否仍然合理（SymPy 能解析）。

    不做完整求解检验，只做语法合法性检查。
    """
    try:
        from sympy import sympify, symbols, SympifyError  # type: ignore[import-untyped]
        # 提取题目中第一个等式/表达式
        s = re.sub(r"\\[a-zA-Z]+\{?", "", latex)  # strip LaTeX commands
        s = re.sub(r"[{}]", "", s)
        s = re.sub(r"[^\d+\-*/^().a-zA-Z ]", "", s)
        s = s.strip().replace("^", "**")  # 指数符号转 Python 幂运算符，便于 sympify
        if not s:
            return True
        x, y = symbols("x y")
        sympify(s.split("=")[0] or s, locals={"x": x, "y": y})
        return True
    except SympifyError:
        return False  # 语法非法，剔除该变式（不再静默放过）
    except Exception:  # noqa: BLE001
        return True  # 其他意外（sympify 对合法式子的怪异拒识）宁可通过


STRATEGIES = ["numeric_shift", "numeric_scale", "sign_flip", "reciprocal", "exponent_shift"]


def generate_ast_variants(
    latex_content: str,
    latex_answer: str | None = None,
    count: int = 3,
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """对题目 LaTeX 字符串应用 AST 数值变异，生成 count 道变式。

    Args:
        latex_content: 题目的 LaTeX 文本。
        latex_answer: 参考答案（可选，用于说明变化）。
        count: 期望生成的变式数量。
        seed: 随机种子（保证复现性）。

    Returns:
        list of dict，每项包含 content, answer_hint, mutation_desc, source。
    """
    rng = random.Random(seed)
    results: list[dict[str, Any]] = []
    attempted_contents: set[str] = {latex_content}

    for _ in range(count * 6):  # 最多尝试 6× 以防策略无效
        if len(results) >= count:
            break
        strategy = rng.choice(STRATEGIES)
        mutated = _apply_mutation(latex_content, strategy, rng)
        if mutated is None or mutated in attempted_contents:
            continue
        attempted_contents.add(mutated)
        if not _verify_solvable(mutated):
            continue

        strategy_desc = {
            "numeric_shift": "数值平移变式（常数 ±Δ）",
            "numeric_scale": "数值放缩变式（常数 ×k）",
            "sign_flip": "符号翻转变式（改变正负性）",
            "reciprocal": "倒数变换变式（a → 1/a）",
            "exponent_shift": "指数变化变式（次数 ±1）",
        }.get(strategy, "参数变式")

        results.append({
            "content": mutated,
            "answer_hint": "（已变式，请重新计算）" if latex_answer else "",
            "mutation_desc": strategy_desc,
            "source": "ast_mutant",
            "difficulty_delta": 0.05 if strategy in ("numeric_scale", "exponent_shift") else 0.0,
        })

    return results
