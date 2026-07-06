"""apex-classifier 提示词模板加载。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache(maxsize=None)
def _load(name: str) -> str:
    return (_DIR / name).read_text(encoding="utf-8")


def classify_prompt(text: str) -> str:
    """构造分类提示词。"""
    return _load("classify.txt").format(text=text)


def knowledge_prompt(text: str) -> str:
    """构造知识点提取提示词。"""
    return _load("knowledge.txt").format(text=text)


def quality_prompt(text: str) -> str:
    """构造质量评估提示词。"""
    return _load("quality.txt").format(text=text)


__all__ = ["classify_prompt", "knowledge_prompt", "quality_prompt"]
