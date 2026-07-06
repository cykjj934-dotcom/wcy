"""批量解析：进度回调、自动去重、并发、失败隔离。"""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from apex_deepseek import DeepSeekClient
from apex_logger import get_logger

from .ai_parser import parse_question
from .models import BatchItemResult, BatchResult, QuestionDict

_logger = get_logger("apex.parser")

ProgressCallback = Callable[[int, str], None]


def _normalize(text: str) -> str:
    return " ".join((text or "").split())


def _content_hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode("utf-8")).hexdigest()


def parse_batch(
    texts: list[str],
    client: DeepSeekClient | None = None,
    *,
    progress_callback: ProgressCallback | None = None,
    max_workers: int = 4,
    dedup: bool = True,
    allow_local_fallback: bool = True,
) -> BatchResult:
    """批量解析多道题。

    - 自动去重：相同（规范化后）题目只解析一次，重复项指向首次结果。
    - 并发解析：可配置并发数（注意 client 需线程安全或用 max_workers=1）。
    - 失败隔离：单题失败只记录该题错误，不影响整体。
    - 进度回调：每完成一题回调一次。

    Args:
        texts: 原始题目文本列表。
        client: DeepSeek 客户端；为 None 时全部走本地解析。
        progress_callback: 进度回调 ``(percent, text)``。
        max_workers: 并发数。
        dedup: 是否去重。
        allow_local_fallback: AI 失败时是否回退本地。

    Returns:
        :class:`BatchResult`。

    Examples:
        >>> r = parse_batch(["求 x^2 的导数", "求 x^2 的导数", "解方程 x-1=0"])
        >>> r.duplicate_count
        1
    """
    total = len(texts)
    items: list[BatchItemResult | None] = [None] * total

    # 1) 去重：标记重复项，收集需解析的唯一索引。
    first_seen: dict[str, int] = {}
    to_parse: list[int] = []
    for i, text in enumerate(texts):
        if dedup:
            h = _content_hash(text)
            if h in first_seen:
                items[i] = BatchItemResult(
                    index=i, raw_text=text, question=None, ok=False,
                    error="重复题目（已跳过解析）", duplicate_of=first_seen[h],
                )
                continue
            first_seen[h] = i
        to_parse.append(i)

    # 2) 并发解析唯一项。
    done = 0

    def _parse_one(idx: int) -> BatchItemResult:
        text = texts[idx]
        try:
            q: QuestionDict = parse_question(
                text, client, allow_local_fallback=allow_local_fallback
            )
            return BatchItemResult(idx, text, q, ok=True)
        except Exception as exc:  # noqa: BLE001 - 单题失败隔离
            _logger.warning("第 %d 题解析失败：%s", idx, exc)
            return BatchItemResult(idx, text, None, ok=False, error=str(exc))

    if to_parse:
        workers = max(1, min(max_workers, len(to_parse)))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="apex-parse") as pool:
            futures = {pool.submit(_parse_one, idx): idx for idx in to_parse}
            for fut in as_completed(futures):
                result = fut.result()
                items[result.index] = result
                done += 1
                if progress_callback:
                    pct = int(done / len(to_parse) * 100)
                    progress_callback(pct, f"已解析 {done}/{len(to_parse)} 题")

    # 3) 回填重复项的解析结果引用（指向首次成功的题目）。
    final = [it for it in items if it is not None]
    for it in final:
        if it.duplicate_of is not None:
            src = items[it.duplicate_of]
            if src is not None and src.question is not None:
                it.question = src.question
                it.ok = True

    final.sort(key=lambda x: x.index)
    return BatchResult(final)
