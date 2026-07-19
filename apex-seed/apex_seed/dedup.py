"""数学等价性去重校验（从 apex-variant 迁移，v5.9）。

防止生成「换汤不换药」的废题。综合三路信号：

1. **文本相似度**：difflib 序列比 + 字符二元组 Jaccard。
2. **结构等价**：用 apex-math 解析题中表达式并做 SymPy 等价判定。
3. **答案等价**：答案表达式是否数学等价。

任意两题相似度 = 文本相似度，并在结构/答案等价时上调，作为最终去重依据。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from apex_math import are_equivalent

# 视为结构等价时的相似度下限（确保被判为重复）。
_STRUCT_DUP_FLOOR = 0.75

_EXPR_TOKEN = re.compile(r"[A-Za-z0-9_^{}\\+\-*/=().√²³]+")


@dataclass
class VariantCandidate:
    """变式题候选。"""
    content: str
    answer: str = ""
    difficulty: float = 0.5


def _char_bigrams(text: str) -> set[str]:
    text = re.sub(r"\s+", "", text)
    return {text[i : i + 2] for i in range(len(text) - 1)} if len(text) > 1 else {text}


def text_similarity(a: str, b: str) -> float:
    """文本相似度（0-1，越大越像）。"""
    a = (a or "").strip()
    b = (b or "").strip()
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    ba, bb = _char_bigrams(a), _char_bigrams(b)
    inter = len(ba & bb)
    union = len(ba | bb)
    jac = inter / union if union else 0.0
    return round(max(seq, jac), 4)


def extract_expressions(text: str) -> list[str]:
    """从题面/答案中粗提取数学表达式片段。"""
    text = text or ""
    dollar = re.findall(r"\$(.+?)\$", text)
    raw = dollar if dollar else _EXPR_TOKEN.findall(text)
    seen: list[str] = []
    for frag in raw:
        frag = frag.strip()
        if len(frag) >= 3 and frag not in seen and re.search(r"[A-Za-z]", frag):
            seen.append(frag)
    return seen


def structural_equivalence(text_a: str, text_b: str) -> bool:
    """判断两段文本中是否存在数学等价的表达式。"""
    exprs_a = extract_expressions(text_a)
    exprs_b = extract_expressions(text_b)
    for ea in exprs_a:
        for eb in exprs_b:
            if ea == eb and len(ea) >= 4:
                return True
            try:
                if are_equivalent(ea, eb):
                    return True
            except Exception:  # noqa: BLE001
                continue
    return False


def answer_equivalent(answer_a: str, answer_b: str) -> bool:
    """两题答案是否数学等价。"""
    answer_a = (answer_a or "").strip()
    answer_b = (answer_b or "").strip()
    if not answer_a or not answer_b:
        return False
    if answer_a == answer_b:
        return True
    try:
        return bool(are_equivalent(answer_a, answer_b))
    except Exception:  # noqa: BLE001
        return False


def similarity_score(
    original_content: str,
    variant_content: str,
    *,
    original_answer: str = "",
    variant_answer: str = "",
) -> float:
    """综合相似度（0-1，越低越好的变式）。"""
    base = text_similarity(original_content, variant_content)
    if structural_equivalence(original_content, variant_content):
        base = max(base, _STRUCT_DUP_FLOOR)
    if answer_equivalent(original_answer, variant_answer) and text_similarity(
        original_content, variant_content
    ) >= 0.5:
        base = max(base, _STRUCT_DUP_FLOOR)
    return round(base, 4)


def is_duplicate(
    original_content: str,
    variant_content: str,
    *,
    original_answer: str = "",
    variant_answer: str = "",
    threshold: float = 0.7,
) -> bool:
    """判断变式题是否与原题重复（相似度超阈值）。"""
    return (
        similarity_score(
            original_content,
            variant_content,
            original_answer=original_answer,
            variant_answer=variant_answer,
        )
        > threshold
    )


def dedup_candidates(
    candidates: list[VariantCandidate], *, threshold: float = 0.7
) -> tuple[list[VariantCandidate], list[VariantCandidate]]:
    """候选变式之间互相去重。保留先出现者，丢弃与已保留项相似度超阈值的后续项。"""
    kept: list[VariantCandidate] = []
    dropped: list[VariantCandidate] = []
    for cand in candidates:
        dup = any(
            is_duplicate(
                k.content,
                cand.content,
                original_answer=k.answer,
                variant_answer=cand.answer,
                threshold=threshold,
            )
            for k in kept
        )
        (dropped if dup else kept).append(cand)
    return kept, dropped
