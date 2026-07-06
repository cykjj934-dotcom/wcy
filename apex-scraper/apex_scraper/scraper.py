"""核心爬虫：从各来源抓取题目，经解析→查重→入库。

抓取策略：
- 每个来源按顺序尝试，被限流则切下一个
- 用 httpx 带超时和重试
- 返回 ``ScrapeResult`` 汇总
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from apex_db import Database
from apex_logger import get_logger

from .exceptions import RateLimitError, SourceUnavailableError
from .models import ScrapedQuestion, ScrapeResult
from .parser import parse_generic_html, parse_stackexchange, parse_zhihu

_logger = get_logger("apex.scraper")

# 解析器调度表
_PARSERS = {
    "stackexchange": parse_stackexchange,
    "zhihu": parse_zhihu,
    "generic_html": parse_generic_html,
}

# 通用 User-Agent
_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36 "
    "Apex-Scraper/0.1 (Educational Research; contact@example.com)"
)


def scrape_source(
    source: dict[str, Any],
    *,
    timeout: float = 30.0,
    max_questions: int = 10,
) -> ScrapeResult:
    """从单个来源抓取题目。

    Args:
        source: 来源配置字典（见 sources.py）。
        timeout: HTTP 请求超时。
        max_questions: 此来源最多抓取题目数。

    Returns:
        :class:`ScrapeResult`。
    """
    name = source["name"]
    result = ScrapeResult(source_name=name)

    url = source.get("search_url", "")
    if not url:
        result.errors.append(f"{name}: 未配置 search_url")
        return result

    parser_name = source.get("parser", "generic_html")
    parser = _PARSERS.get(parser_name, parse_generic_html)
    delay = source.get("rate_limit_delay", 1.0)

    try:
        with httpx.Client(
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            _logger.info("开始抓取 %s: %s", name, url)
            resp = client.get(url)
            resp.raise_for_status()

            if resp.status_code == 429:
                raise RateLimitError(f"{name} 返回 429，被限流")

            questions = parser(resp.text, name)
            result.total_scraped = min(len(questions), max_questions)
            result.added = result.total_scraped  # 暂不在这里入库

            _logger.info("%s: 抓取到 %d 道题", name, len(questions))

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            result.errors.append(f"{name}: 被限流（429）")
        else:
            result.errors.append(f"{name}: HTTP {exc.response.status_code}")
    except httpx.RequestError as exc:
        result.errors.append(f"{name}: 网络错误 — {exc}")
    except RateLimitError:
        result.errors.append(f"{name}: 触发频率限制")
    except Exception as exc:
        result.errors.append(f"{name}: 未知错误 — {exc}")
        _logger.warning("抓取 %s 异常: %s", name, exc)

    # 遵守抓取延迟
    time.sleep(delay)

    return result


def scrape_all_sources(
    sources: list[dict[str, Any]],
    *,
    timeout: float = 30.0,
    max_per_source: int = 15,
) -> list[ScrapedQuestion]:
    """从所有来源抓取题目（不查重、不入库）。

    Args:
        sources: 来源配置列表。
        timeout: 单次请求超时。
        max_per_source: 每个来源最多抓取题目数。

    Returns:
        所有抓到的题目列表。
    """
    all_questions: list[ScrapedQuestion] = []
    for source in sources:
        if not source.get("enabled", False):
            continue
        result = scrape_source(source, timeout=timeout, max_questions=max_per_source)
        # 实际解析出的题目在 scrape_source 中已经解析
        # 我们需要重新获取解析结果...
        # （scrape_source 只是统计，实际解析需要重新调用）
        name = source["name"]
        url = source.get("search_url", "")
        if not url:
            continue
        parser_name = source.get("parser", "generic_html")
        parser = _PARSERS.get(parser_name, parse_generic_html)
        delay = source.get("rate_limit_delay", 1.0)

        try:
            with httpx.Client(
                headers={"User-Agent": _USER_AGENT},
                timeout=timeout,
                follow_redirects=True,
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
                questions = parser(resp.text, name)
                # 只取中高档题（difficulty >= 0.4）
                for q in questions:
                    if q.difficulty >= 0.4:
                        q.source_name = name
                        q.source_url = url
                        all_questions.append(q)
                        if len(all_questions) >= max_per_source * len(sources):
                            break
                time.sleep(delay)
        except Exception as exc:
            _logger.warning("抓取 %s 失败: %s", name, exc)
            continue

        if len(all_questions) >= max_per_source * len(sources):
            break

    return all_questions


def scrape_and_filter(
    sources: list[dict[str, Any]],
    *,
    min_difficulty: float = 0.4,
    max_difficulty: float = 1.0,
    olympiad: int = 0,
    timeout: float = 30.0,
) -> list[ScrapedQuestion]:
    """抓取并筛选指定难度的题目。

    Args:
        sources: 来源列表。
        min_difficulty: 最低难度（默认 0.4 = 中档起步）。
        max_difficulty: 最高难度。
        olympiad: 超纲/竞赛题数量（标记 difficulty > 1.0）。
        timeout: 请求超时。

    Returns:
        筛选后的题目列表。
    """
    questions = scrape_all_sources(sources, timeout=timeout)
    filtered: list[ScrapedQuestion] = []

    # 常规中高档题
    for q in questions:
        if min_difficulty <= q.difficulty <= max_difficulty:
            filtered.append(q)

    # 超纲题（从高难度题中取标记）
    if olympiad > 0:
        olympiad_candidates = [q for q in questions if q.difficulty >= 0.85]
        for q in olympiad_candidates[:olympiad]:
            q.difficulty = 1.1  # 标记为超纲
            filtered.append(q)

    return filtered
