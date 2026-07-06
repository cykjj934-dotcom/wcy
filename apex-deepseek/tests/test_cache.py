"""结果缓存测试。"""

from __future__ import annotations

from apex_deepseek import ChatMessage, ChatResponse, ResponseCache, Role, Usage, make_key


def _resp(content: str = "x") -> ChatResponse:
    return ChatResponse(content=content, usage=Usage(prompt_tokens=1))


def test_make_key_stable_and_normalized() -> None:
    m1 = [ChatMessage(Role.USER, "求  导数")]
    m2 = [ChatMessage(Role.USER, "求 导数")]  # 多空格归一化后相同
    assert make_key(m1, "model") == make_key(m2, "model")


def test_make_key_differs_by_params() -> None:
    m = [ChatMessage(Role.USER, "x")]
    assert make_key(m, "model", temperature=0.1) != make_key(m, "model", temperature=0.9)


def test_get_set() -> None:
    cache = ResponseCache()
    cache.set("k", _resp("缓存内容"))
    got = cache.get("k")
    assert got is not None
    assert got.content == "缓存内容"
    assert got.cached is True


def test_miss_returns_none() -> None:
    cache = ResponseCache()
    assert cache.get("nope") is None
    assert cache.misses == 1


def test_ttl_expiry() -> None:
    clock = {"t": 1000.0}
    cache = ResponseCache(ttl_seconds=10, clock=lambda: clock["t"])
    cache.set("k", _resp())
    clock["t"] = 1005.0
    assert cache.get("k") is not None  # 未过期
    clock["t"] = 1020.0
    assert cache.get("k") is None  # 过期


def test_lru_eviction() -> None:
    cache = ResponseCache(max_size=2)
    cache.set("a", _resp("a"))
    cache.set("b", _resp("b"))
    cache.get("a")  # 触达 a，使 b 成为最旧
    cache.set("c", _resp("c"))  # 淘汰 b
    assert cache.get("b") is None
    assert cache.get("a") is not None
    assert cache.get("c") is not None


def test_hit_rate() -> None:
    cache = ResponseCache()
    cache.set("k", _resp())
    cache.get("k")  # hit
    cache.get("x")  # miss
    assert cache.hit_rate == 0.5


def test_clear() -> None:
    cache = ResponseCache()
    cache.set("k", _resp())
    cache.clear()
    assert len(cache) == 0
    assert cache.hits == 0
