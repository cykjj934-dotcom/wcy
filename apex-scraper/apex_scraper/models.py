"""爬虫数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ScrapedQuestion:
    """从网页解析出的一道题。"""

    content: str
    answer: str = ""
    category: str = ""
    sub_category: str = ""
    solution: str = ""  # 解析/解法
    difficulty: float = 0.5
    source_url: str = ""
    source_name: str = ""
    is_classic: bool = False
    knowledge_tags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ScrapeResult:
    """单次爬取结果。"""

    source_name: str
    total_scraped: int = 0
    added: int = 0
    skipped_duplicates: int = 0
    skipped_low_quality: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DailyReport:
    """每日管线的汇总报告。"""

    date: str
    total_scraped: int = 0
    total_added: int = 0
    total_skipped_duplicates: int = 0
    medium_high_added: int = 0   # 中档题 0.4-0.7
    advanced_added: int = 0      # 高档题 0.7-1.0
    olympiad_added: int = 0      # 超纲/竞赛题 >1.0 标记
    errors: list[str] = field(default_factory=list)
