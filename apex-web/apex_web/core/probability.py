"""概率统计模块 - 排列组合、概率计算、统计分析。

提供：
- 排列组合：排列数、组合数、阶乘
- 概率计算：古典概型、二项分布、正态分布
- 统计分析：均值、方差、标准差、中位数
"""

from __future__ import annotations

import math
from typing import Any


# ═══════════════════════════════════════════════════════════════════
# 排列组合
# ═══════════════════════════════════════════════════════════════════

def factorial(n: int) -> dict[str, Any]:
    """计算阶乘 n!"""
    if n < 0:
        return {"success": False, "error": "阶乘的参数必须是非负整数"}
    if n > 1000:
        return {"success": False, "error": "数值过大，无法计算"}

    result = math.factorial(n)
    return {
        "success": True,
        "result": result,
        "formula": f"{n}! = {result}",
    }


def permutation(n: int, k: int) -> dict[str, Any]:
    """排列数 P(n, k) = n!/(n-k)!"""
    if n < 0 or k < 0:
        return {"success": False, "error": "参数必须是非负整数"}
    if k > n:
        return {"success": False, "error": "k 不能大于 n"}

    result = math.perm(n, k)
    return {
        "success": True,
        "result": result,
        "n": n,
        "k": k,
        "formula": f"P({n},{k}) = {n}! / ({n}-{k})! = {result}",
        "steps": [
            f"排列数 P({n},{k}) 表示从 {n} 个元素中取 {k} 个的排列数",
            f"P({n},{k}) = {n}! / ({n}-{k})!",
            f"       = {result}",
        ],
    }


def combination(n: int, k: int) -> dict[str, Any]:
    """组合数 C(n, k) = n!/(k!(n-k)!)"""
    if n < 0 or k < 0:
        return {"success": False, "error": "参数必须是非负整数"}
    if k > n:
        return {"success": False, "error": "k 不能大于 n"}

    result = math.comb(n, k)
    return {
        "success": True,
        "result": result,
        "n": n,
        "k": k,
        "formula": f"C({n},{k}) = {n}! / ({k}!×({n}-{k})!) = {result}",
        "steps": [
            f"组合数 C({n},{k}) 表示从 {n} 个元素中取 {k} 个的组合数",
            f"C({n},{k}) = {n}! / ({k}! × ({n}-{k})!)",
            f"       = {result}",
        ],
    }


# ═══════════════════════════════════════════════════════════════════
# 概率计算
# ═══════════════════════════════════════════════════════════════════

def classical_probability(favorable: int, total: int) -> dict[str, Any]:
    """古典概型概率计算。"""
    if total <= 0:
        return {"success": False, "error": "总数必须大于0"}
    if favorable < 0:
        return {"success": False, "error": "有利事件数不能为负"}
    if favorable > total:
        return {"success": False, "error": "有利事件数不能大于总数"}

    prob = favorable / total
    percent = prob * 100

    return {
        "success": True,
        "probability": prob,
        "percentage": percent,
        "favorable": favorable,
        "total": total,
        "formula": f"P = {favorable}/{total} = {prob:.4f}",
        "steps": [
            f"总可能数：{total}",
            f"有利事件数：{favorable}",
            f"概率 P = {favorable}/{total} = {prob:.4f} = {percent:.2f}%",
        ],
    }


def binomial_probability(n: int, k: int, p: float) -> dict[str, Any]:
    """二项分布概率 P(X=k) = C(n,k) × p^k × (1-p)^(n-k)"""
    if n < 0 or k < 0:
        return {"success": False, "error": "n 和 k 必须是非负整数"}
    if k > n:
        return {"success": False, "error": "k 不能大于 n"}
    if p < 0 or p > 1:
        return {"success": False, "error": "概率 p 必须在 [0, 1] 之间"}

    comb = math.comb(n, k)
    prob = comb * (p ** k) * ((1 - p) ** (n - k))

    # 累积概率
    cumulative = 0.0
    for i in range(k + 1):
        cumulative += math.comb(n, i) * (p ** i) * ((1 - p) ** (n - i))

    return {
        "success": True,
        "probability": prob,
        "cumulative_probability": cumulative,
        "n": n,
        "k": k,
        "p": p,
        "mean": n * p,
        "variance": n * p * (1 - p),
        "formula": f"P(X={k}) = C({n},{k}) × {p}^{k} × {(1-p)}^({n}-{k}) = {prob:.6f}",
        "steps": [
            f"二项分布：n={n} 次试验，每次成功概率 p={p}",
            f"求恰好成功 {k} 次的概率",
            f"P(X={k}) = C({n},{k}) × p^{k} × (1-p)^({n}-{k})",
            f"       = {comb} × {p**k:.6f} × {(1-p)**(n-k):.6f}",
            f"       = {prob:.6f}",
        ],
    }


def normal_probability(x: float, mu: float = 0, sigma: float = 1) -> dict[str, Any]:
    """正态分布概率密度和累积概率。"""
    if sigma <= 0:
        return {"success": False, "error": "标准差必须大于0"}

    # 概率密度函数
    pdf = (1 / (sigma * math.sqrt(2 * math.pi))) * math.exp(-0.5 * ((x - mu) / sigma) ** 2)

    # 累积分布函数（用误差函数近似）
    cdf = 0.5 * (1 + math.erf((x - mu) / (sigma * math.sqrt(2))))

    # 标准分（z-score）
    z_score = (x - mu) / sigma

    return {
        "success": True,
        "x": x,
        "mean": mu,
        "std_dev": sigma,
        "z_score": z_score,
        "pdf": pdf,
        "cdf": cdf,
        "probability_less": cdf,
        "probability_greater": 1 - cdf,
        "formula": f"f(x) = 1/(σ√(2π)) × e^(-(x-μ)²/(2σ²))",
        "steps": [
            f"正态分布：均值 μ={mu}, 标准差 σ={sigma}",
            f"计算 x={x} 处的概率",
            f"标准分 z = (x-μ)/σ = ({x}-{mu})/{sigma} = {z_score:.4f}",
            f"概率密度 f({x}) = {pdf:.6f}",
            f"累积概率 P(X ≤ {x}) = {cdf:.4f} = {cdf*100:.2f}%",
        ],
    }


def normal_between(a: float, b: float, mu: float = 0, sigma: float = 1) -> dict[str, Any]:
    """正态分布在区间 [a, b] 内的概率。"""
    if sigma <= 0:
        return {"success": False, "error": "标准差必须大于0"}

    cdf_a = 0.5 * (1 + math.erf((a - mu) / (sigma * math.sqrt(2))))
    cdf_b = 0.5 * (1 + math.erf((b - mu) / (sigma * math.sqrt(2))))

    prob = cdf_b - cdf_a

    return {
        "success": True,
        "a": a,
        "b": b,
        "mean": mu,
        "std_dev": sigma,
        "probability": prob,
        "probability_percent": prob * 100,
        "formula": f"P({a} ≤ X ≤ {b}) = Φ(({b}-μ)/σ) - Φ(({a}-μ)/σ)",
    }


# ═══════════════════════════════════════════════════════════════════
# 统计分析
# ═══════════════════════════════════════════════════════════════════

def descriptive_stats(data_str: str) -> dict[str, Any]:
    """描述性统计分析。

    Args:
        data_str: 数据字符串，用逗号或空格分隔

    Returns:
        包含均值、中位数、方差、标准差等统计量的字典
    """
    # 解析数据
    data = []
    for part in data_str.replace(',', ' ').split():
        try:
            data.append(float(part))
        except ValueError:
            continue

    if len(data) == 0:
        return {"success": False, "error": "没有有效的数据"}

    n = len(data)
    sorted_data = sorted(data)

    # 均值
    mean = sum(data) / n

    # 中位数
    if n % 2 == 0:
        median = (sorted_data[n // 2 - 1] + sorted_data[n // 2]) / 2
    else:
        median = sorted_data[n // 2]

    # 众数（简单实现）
    from collections import Counter
    freq = Counter(data)
    max_freq = max(freq.values())
    mode = [x for x, f in freq.items() if f == max_freq]

    # 方差（样本方差除以 n-1）
    variance = sum((x - mean) ** 2 for x in data) / (n - 1) if n > 1 else 0
    std_dev = math.sqrt(variance)

    # 总体方差
    pop_variance = sum((x - mean) ** 2 for x in data) / n
    pop_std_dev = math.sqrt(pop_variance)

    # 极差
    data_range = max(data) - min(data)

    # 四分位数
    def percentile(sorted_arr, p):
        k = (len(sorted_arr) - 1) * p
        f = int(k)
        c = k - f
        if f + 1 < len(sorted_arr):
            return sorted_arr[f] + c * (sorted_arr[f + 1] - sorted_arr[f])
        return sorted_arr[f]

    q1 = percentile(sorted_data, 0.25)
    q3 = percentile(sorted_data, 0.75)
    iqr = q3 - q1

    return {
        "success": True,
        "count": n,
        "sum": sum(data),
        "mean": mean,
        "median": median,
        "mode": mode,
        "mode_frequency": max_freq,
        "variance": variance,
        "std_dev": std_dev,
        "population_variance": pop_variance,
        "population_std_dev": pop_std_dev,
        "min": min(data),
        "max": max(data),
        "range": data_range,
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "data": data,
        "sorted_data": sorted_data,
    }


# ═══════════════════════════════════════════════════════════════════
# 工具目录
# ═══════════════════════════════════════════════════════════════════

PROBABILITY_TOOLS = {
    "factorial": {
        "name": "阶乘",
        "description": "计算 n! 的值",
        "icon": "!",
        "category": "排列组合",
        "params": [
            {"name": "n", "label": "n", "placeholder": "例如：5"},
        ],
    },
    "permutation": {
        "name": "排列数",
        "description": "计算 P(n, k) 排列数",
        "icon": "P",
        "category": "排列组合",
        "params": [
            {"name": "n", "label": "总数 n", "placeholder": "例如：10"},
            {"name": "k", "label": "选取 k", "placeholder": "例如：3"},
        ],
    },
    "combination": {
        "name": "组合数",
        "description": "计算 C(n, k) 组合数",
        "icon": "C",
        "category": "排列组合",
        "params": [
            {"name": "n", "label": "总数 n", "placeholder": "例如：10"},
            {"name": "k", "label": "选取 k", "placeholder": "例如：3"},
        ],
    },
    "classical": {
        "name": "古典概型",
        "description": "计算古典概型概率",
        "icon": "🎲",
        "category": "概率计算",
        "params": [
            {"name": "favorable", "label": "有利事件数", "placeholder": "例如：1"},
            {"name": "total", "label": "总可能数", "placeholder": "例如：6"},
        ],
    },
    "binomial": {
        "name": "二项分布",
        "description": "计算二项分布概率",
        "icon": "📊",
        "category": "概率计算",
        "params": [
            {"name": "n", "label": "试验次数 n", "placeholder": "例如：10"},
            {"name": "k", "label": "成功次数 k", "placeholder": "例如：5"},
            {"name": "p", "label": "单次成功概率 p", "placeholder": "例如：0.5"},
        ],
    },
    "normal": {
        "name": "正态分布",
        "description": "计算正态分布概率密度和累积概率",
        "icon": "🔔",
        "category": "概率计算",
        "params": [
            {"name": "x", "label": "x 值", "placeholder": "例如：1.96"},
            {"name": "mu", "label": "均值 μ（默认0）", "placeholder": "默认 0"},
            {"name": "sigma", "label": "标准差 σ（默认1）", "placeholder": "默认 1"},
        ],
    },
    "normal-between": {
        "name": "正态区间概率",
        "description": "计算正态分布在区间内的概率",
        "icon": "📈",
        "category": "概率计算",
        "params": [
            {"name": "a", "label": "下限 a", "placeholder": "例如：-1"},
            {"name": "b", "label": "上限 b", "placeholder": "例如：1"},
            {"name": "mu", "label": "均值 μ（默认0）", "placeholder": "默认 0"},
            {"name": "sigma", "label": "标准差 σ（默认1）", "placeholder": "默认 1"},
        ],
    },
    "descriptive": {
        "name": "描述性统计",
        "description": "计算均值、方差、标准差等统计量",
        "icon": "📋",
        "category": "统计分析",
        "params": [
            {"name": "data", "label": "数据（逗号或空格分隔）", "placeholder": "例如：1, 2, 3, 4, 5"},
        ],
    },
}


# ── 工具分发（供 /api/probability/{tool_name} 路由使用）
_PROB_DISPATCH = {
    "factorial": factorial,
    "permutation": permutation,
    "combination": combination,
    "classical": classical_probability,
    "binomial": binomial_probability,
    "normal": normal_probability,
    "normal-between": normal_between,
    "descriptive": descriptive_stats,
}


def calculate_probability(tool_name: str, params: dict[str, Any]) -> dict[str, Any]:
    """统一概率统计工具分发入口。"""
    fn = _PROB_DISPATCH.get(tool_name)
    if fn is None:
        return {"success": False, "error": f"未知工具：{tool_name}"}
    # 过滤空值参数并转换类型（int / float）
    def _int(v, default=None):
        if v is None or str(v).strip() == "":
            return default
        try:
            return int(float(v))
        except (ValueError, TypeError):
            return default

    def _float(v, default=None):
        if v is None or str(v).strip() == "":
            return default
        try:
            return float(v)
        except (ValueError, TypeError):
            return default

    clean = {k: v for k, v in params.items() if v is not None and str(v).strip() != ""}
    tool_def = PROBABILITY_TOOLS.get(tool_name, {})
    param_defs = tool_def.get("params", [])
    kwargs = {}
    for p in param_defs:
        name = p["name"]
        if name in clean:
            v = clean[name]
        elif name == "data":
            kwargs["data_str"] = ""
            continue
        else:
            v = None  # will be caught by next block
        if name in ("n", "k", "favorable", "total"):
            kwargs[name] = _int(v, 0)
        elif name in ("p", "a", "b", "x", "mu", "sigma"):
            kwargs[name] = _float(v, 0)
        elif name == "data":
            kwargs["data_str"] = str(v)
    return fn(**kwargs)


def list_probability_tools() -> dict[str, Any]:
    """列出所有概率统计工具。"""
    categories = {}
    for tool_id, tool in PROBABILITY_TOOLS.items():
        cat = tool.get("category", "其他")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(tool_id)

    return {
        "tools": PROBABILITY_TOOLS,
        "categories": categories,
    }
