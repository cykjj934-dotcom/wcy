"""结果缓存。

对相同（规范化后）的请求复用 AI 结果，节省 token 与时间。采用 TTL + LRU
上限的内存缓存；时间源可注入以便测试。
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import replace
from typing import Callable

from .models import ChatMessage, ChatResponse


def make_key(messages: list[ChatMessage], model: str, **params: object) -> str:
    """为一次请求生成缓存键（对消息内容做规范化）。

    Args:
        messages: 消息列表。
        model: 模型名。
        **params: 影响结果的其它参数（temperature 等）。

    Returns:
        十六进制缓存键。
    """
    payload = {
        "model": model,
        "messages": [
            {"role": m.role.value, "content": " ".join(m.content.split())}
            for m in messages
        ],
        "params": {k: params[k] for k in sorted(params)},
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ResponseCache:
    """带 TTL 与容量上限的响应缓存。"""

    def __init__(
        self,
        *,
        ttl_seconds: float = 3600.0,
        max_size: int = 512,
        clock: Callable[[], float] | None = None,
    ) -> None:
        """
        Args:
            ttl_seconds: 缓存有效期（秒）。
            max_size: 最大缓存条数（超出按 LRU 淘汰）。
            clock: 时间源，缺省 ``time.time``（测试可注入）。
        """
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._clock = clock or time.time
        self._store: OrderedDict[str, tuple[float, ChatResponse]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> ChatResponse | None:
        """读取缓存；未命中或已过期返回 None。"""
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return None
        ts, response = entry
        if self._clock() - ts > self._ttl:
            del self._store[key]
            self.misses += 1
            return None
        self._store.move_to_end(key)  # LRU 触达
        self.hits += 1
        return replace(response, cached=True)

    def set(self, key: str, response: ChatResponse) -> None:
        """写入缓存（超出容量按 LRU 淘汰最旧项）。"""
        self._store[key] = (self._clock(), response)
        self._store.move_to_end(key)
        while len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        """清空缓存。"""
        self._store.clear()
        self.hits = 0
        self.misses = 0

    @property
    def hit_rate(self) -> float:
        """缓存命中率。"""
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total else 0.0

    def __len__(self) -> int:
        return len(self._store)
