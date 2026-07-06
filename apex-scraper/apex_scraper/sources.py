"""题目来源配置。

每个来源是一个 dict，包含 name/url/parser 字段。
`parser` 指定解析策略：'stackexchange' | 'cnblog' | 'zhihu' | 'generic_html'。
"""

from __future__ import annotations

from typing import Any

# 公开数学题来源（无需登录、可自由访问）
# 按优先级排序：先爬高质量来源，被限流再切下一个
SOURCES: list[dict[str, Any]] = [
    # 1) Math StackExchange — 高分投票题（英文，但数学无国界）
    {
        "name": "math.stackexchange",
        "base_url": "https://math.stackexchange.com",
        "search_url": "https://math.stackexchange.com/questions/tagged/"
                       "algebra-precalculus+or+calculus+or+trigonometry?sort=votes&pagesize=50",
        "parser": "stackexchange",
        "language": "en",
        "enabled": True,
        "rate_limit_delay": 2.0,  # 每个请求间隔秒数
    },
    # 2) 中文数学社区 — 知乎数学话题（需通过 API 或静态页面）
    {
        "name": "zhihu-math",
        "base_url": "https://www.zhihu.com",
        "search_url": "https://www.zhihu.com/topic/19551207/top-answers",
        "parser": "zhihu",
        "language": "zh",
        "enabled": True,
        "rate_limit_delay": 3.0,
    },
    # 3) 通用 HTML 解析器 — 适配任意题目页面
    {
        "name": "generic",
        "base_url": "",
        "search_url": "",
        "parser": "generic_html",
        "language": "any",
        "enabled": False,  # 默认关闭，需用户配置具体 URL
        "rate_limit_delay": 1.0,
    },
]

# 知识图谱 → 搜索关键词映射（用于在 StackExchange 等站点按主题搜题）
TOPIC_SEARCH_TERMS: dict[str, list[str]] = {
    "函数与导数": ["calculus", "derivative", "function", "limit", "integration"],
    "数列与不等式": ["sequence", "series", "inequality", "summation"],
    "立体几何": ["geometry", "solid geometry", "vector"],
    "平面解析几何": ["analytic geometry", "conic sections", "coordinate geometry"],
    "概率统计": ["probability", "statistics", "combinatorics"],
    "基础工具": ["algebra", "complex numbers", "set theory"],
    "三角函数": ["trigonometry", "trigonometric functions"],
    "推理与证明": ["proof", "induction", "contradiction"],
}


def get_enabled_sources() -> list[dict[str, Any]]:
    """返回所有启用的来源。"""
    return [s for s in SOURCES if s.get("enabled", False)]


def get_search_terms(category: str) -> list[str]:
    """返回某模块对应的搜索关键词。"""
    return TOPIC_SEARCH_TERMS.get(category, [category])
