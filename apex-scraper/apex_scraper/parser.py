"""HTML 解析器：把各种来源的 HTML 页面转为结构化题目。

每个解析器函数签名：``(html: str, source_name: str) -> list[ScrapedQuestion]``。
"""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from .exceptions import ParseError
from .models import ScrapedQuestion


def parse_stackexchange(html: str, source_name: str = "math.stackexchange") -> list[ScrapedQuestion]:
    """解析 Math StackExchange 页面（题目列表或详情页）。

    SE 的典型结构：
    - 题目列表：``.question-summary`` 或 ``.s-post-summary``
    - 题目详情：``.question .s-prose`` 为题干，``.answer.accepted-answer .s-prose`` 为标准答案
    """
    soup = BeautifulSoup(html, "html.parser")
    questions: list[ScrapedQuestion] = []

    # 检测是题目列表页还是详情页
    summaries = soup.select(".s-post-summary, .question-summary")
    if summaries:
        for item in summaries:
            try:
                q = _parse_se_summary(item, source_name)
                if q:
                    questions.append(q)
            except Exception:
                continue
    else:
        # 单个题目详情页
        q = _parse_se_detail(soup, source_name)
        if q:
            questions.append(q)

    return questions


def _parse_se_summary(item: Tag, source_name: str = "math.stackexchange") -> ScrapedQuestion | None:
    """解析 StackExchange 题目列表中的一条摘要。"""
    # 题目标题
    title_el = item.select_one(".s-link, .question-hyperlink")
    if not title_el:
        return None
    title = title_el.get_text(strip=True)

    # 摘要
    excerpt_el = item.select_one(".s-post-summary--content-excerpt, .excerpt")
    excerpt = excerpt_el.get_text(strip=True) if excerpt_el else ""

    # 投票数（用作难度/质量信号）
    votes_el = item.select_one(".s-post-summary--stats-item-number, .vote-count-post strong")
    votes = 0
    if votes_el:
        try:
            votes = int(votes_el.get_text(strip=True))
        except (ValueError, TypeError):
            pass

    # 标签（用作分类）
    tags = [t.get_text(strip=True) for t in item.select(".post-tag, .s-tag")]

    # 从标签推断分类（_infer_category 接受字符串）
    category = _infer_category(" ".join(tags))

    # 从投票数推断难度（高分 = 非平凡题）
    difficulty = _votes_to_difficulty(votes)

    content = title
    if excerpt:
        content = f"{title}\n\n{excerpt}"

    return ScrapedQuestion(
        content=content,
        answer="",  # 列表页没有答案，需后续获取
        category=category,
        difficulty=difficulty,
        source_url="",
        source_name=source_name,
        knowledge_tags=tags,
    )


def _parse_se_detail(soup: BeautifulSoup, source_name: str) -> ScrapedQuestion | None:
    """解析 StackExchange 单个题目详情页。"""
    # 题干
    question_div = soup.select_one(".question .s-prose, #question .post-text")
    if not question_div:
        return None
    content = question_div.get_text("\n", strip=True)

    # 答案（优先采纳答案）
    answer_div = soup.select_one(".answer.accepted-answer .s-prose, .accepted-answer .post-text")
    if not answer_div:
        answer_div = soup.select_one(".answer .s-prose, .answer .post-text")
    answer = answer_div.get_text("\n", strip=True) if answer_div else ""

    # 标签
    tags = [t.get_text(strip=True) for t in soup.select(".post-tag, .js-post-tag-list-item a")]
    category = _infer_category(" ".join(tags))

    votes_el = soup.select_one(".js-vote-count, .vote-count-post")
    votes = 0
    if votes_el:
        try:
            votes = int(votes_el.get_text(strip=True))
        except (ValueError, TypeError):
            pass

    difficulty = _votes_to_difficulty(votes)

    return ScrapedQuestion(
        content=content,
        answer=answer,
        category=category,
        difficulty=difficulty,
        source_url="",
        source_name=source_name,
        knowledge_tags=tags,
    )


def parse_zhihu(html: str, source_name: str = "zhihu-math") -> list[ScrapedQuestion]:
    """解析知乎数学话题页。"""
    soup = BeautifulSoup(html, "html.parser")
    questions: list[ScrapedQuestion] = []

    for item in soup.select(".List-item, .ContentItem"):
        try:
            title_el = item.select_one(".ContentItem-title a, h2 a")
            if not title_el:
                continue
            title = title_el.get_text(strip=True)

            content_el = item.select_one(".RichContent-inner, .ContentItem-excerpt")
            content = content_el.get_text("\n", strip=True) if content_el else title

            # 提取可能的数学公式（$...$ 包裹）
            math_parts = re.findall(r"\$[^$]+\$", content)
            if len(math_parts) < 2:
                continue  # 跳过非数学内容

            difficulty = 0.5  # 默认中等
            category = _infer_category(title)

            questions.append(ScrapedQuestion(
                content=content,
                answer="",
                category=category,
                difficulty=difficulty,
                source_url="",
                source_name=source_name,
            ))
        except Exception:
            continue

    return questions


def parse_generic_html(html: str, source_name: str = "generic") -> list[ScrapedQuestion]:
    """通用 HTML 解析器：尝试从任意页面提取题目+答案。

    启发式策略：
    1. 寻找包含数学公式（$...$ 或 $$...$$）的文本块作为题干
    2. 紧随其后的文本块作为答案
    """
    soup = BeautifulSoup(html, "html.parser")
    questions: list[ScrapedQuestion] = []

    # 移除 script/style 标签
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    # 寻找所有包含数学公式的段落
    math_blocks: list[Tag] = []
    for tag in soup.find_all(["p", "div", "section", "article"]):
        text = tag.get_text()
        if "$" in text and len(text) > 20:
            math_blocks.append(tag)

    for i, block in enumerate(math_blocks):
        content = block.get_text("\n", strip=True)
        if len(content) < 20:  # 与上面 len(text) > 20 保持一致
            continue

        answer = ""
        # 尝试在附近找答案（下一个兄弟节点）
        if i + 1 < len(math_blocks):
            next_text = math_blocks[i + 1].get_text("\n", strip=True)
            if len(next_text) < len(content) * 3:  # 答案通常比题干短
                answer = next_text

        questions.append(ScrapedQuestion(
            content=content[:2000],  # 截断过长内容
            answer=answer[:1000],
            category=_infer_category(content),
            difficulty=0.5,
            source_url="",
            source_name=source_name,
        ))

    return questions


# ---------------------------------------------------------------------------
# 辅助函数
# ---------------------------------------------------------------------------

_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "函数与导数": ["calculus", "derivative", "function", "limit", "integral",
                "导数", "函数", "极限", "积分", "微分", "切线"],
    "数列与不等式": ["sequence", "series", "inequality", "sum",
                  "数列", "不等式", "求和", "通项"],
    "立体几何": ["geometry", "solid", "vector", "3d", "sphere",
               "立体", "几何", "向量", "球", "正方体"],
    "平面解析几何": ["analytic geometry", "conic", "ellipse", "parabola", "hyperbola",
                  "解析几何", "椭圆", "抛物线", "双曲线", "圆"],
    "概率统计": ["probability", "statistics", "combinatorics", "expectation",
               "概率", "统计", "排列", "组合", "期望", "方差"],
    "三角函数": ["trigonometry", "sine", "cosine", "tangent", "triangle",
               "三角函数", "正弦", "余弦", "解三角形"],
    "基础工具": ["algebra", "complex", "set", "logic",
               "集合", "复数", "向量", "逻辑", "命题"],
    "推理与证明": ["proof", "induction", "contradiction", "证明", "归纳", "反证"],
}


def _infer_category(text: str) -> str:
    """从文本关键词推断题目分类。"""
    text_lower = (text or "").lower()
    scores: dict[str, int] = {}
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        scores[cat] = sum(1 for kw in keywords if kw.lower() in text_lower)
    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    return best if scores[best] > 0 else "基础工具"


def _votes_to_difficulty(votes: int) -> float:
    """将投票数映射为难度（0-1）。

    高投票题通常更有深度，但不会极难（因为极难题得不到足够投票）。
    """
    if votes >= 50:
        return 0.9
    if votes >= 20:
        return 0.75
    if votes >= 10:
        return 0.6
    if votes >= 5:
        return 0.45
    return 0.3
