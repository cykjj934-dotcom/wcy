"""提示词模板加载。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache(maxsize=None)
def _load(name: str) -> str:
    path = _DIR / name
    return path.read_text(encoding="utf-8")


def question_parse_prompt(raw_text: str) -> str:
    """构造题目解析提示词。"""
    return _load("question_parse.txt").format(raw_text=raw_text)


def solution_parse_prompt(problem: str, solution_text: str) -> str:
    """构造解答拆分提示词。"""
    return _load("solution_parse.txt").format(problem=problem, solution_text=solution_text)


def knowledge_extract_prompt(question_text: str, solution_text: str) -> str:
    """构造考点提取提示词。"""
    return _load("knowledge_extract.txt").format(
        question_text=question_text, solution_text=solution_text
    )


__all__ = [
    "knowledge_extract_prompt",
    "question_parse_prompt",
    "solution_parse_prompt",
]
