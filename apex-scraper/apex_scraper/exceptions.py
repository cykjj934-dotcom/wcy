"""apex-scraper 异常定义。"""

from __future__ import annotations


class ScraperError(Exception):
    """爬虫通用异常。"""
    pass


class SourceUnavailableError(ScraperError):
    """题目来源不可用（网络不通/网站改版）。"""
    pass


class ParseError(ScraperError):
    """题目解析失败（HTML 结构变化/格式不兼容）。"""
    pass


class RateLimitError(ScraperError):
    """被来源站限流。"""
    pass
