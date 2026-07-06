"""DeepSeek 客户端测试（离线，注入 ScriptedTransport）。"""

from __future__ import annotations

import pytest

from apex_config import AppConfig, CostTracker
from apex_deepseek import (
    APIError,
    AgentRole,
    BudgetExceededError,
    ChatMessage,
    DeepSeekClient,
    ResponseCache,
    Role,
    StreamChunk,
    StructuredOutputError,
    Usage,
)
from apex_deepseek.exceptions import RateLimitError, RetryableError
from apex_deepseek.transport import ScriptedTransport

from ds_helpers import make_response


def test_chat_returns_full_response(make_client) -> None:
    tp = ScriptedTransport([make_response("答案是 2x", reasoning="对 x^2 求导")])
    client = make_client(tp)
    resp = client.chat([ChatMessage(Role.USER, "求 x^2 的导数")])
    assert resp.content == "答案是 2x"
    assert resp.reasoning_content == "对 x^2 求导"
    assert resp.usage.total_tokens == 35
    assert resp.cost > 0
    assert resp.model == "deepseek-reasoner"


def test_usage_tracked_in_monitor(make_client) -> None:
    tp = ScriptedTransport([make_response()])
    client = make_client(tp)
    client.chat([ChatMessage(Role.USER, "hi")], call_type="socratic", xp_gained=10)
    assert client.cost_monitor.total_cost() > 0
    assert client.cost_monitor.records[0].call_type == "socratic"


def test_r1_model_used_in_payload(make_client) -> None:
    tp = ScriptedTransport([make_response()])
    client = make_client(tp)
    client.chat([ChatMessage(Role.USER, "hi")])
    assert tp.calls[0]["model"] == "deepseek-reasoner"


def test_retry_then_success(make_client) -> None:
    tp = ScriptedTransport([RetryableError("网络抖动"), make_response("恢复了")])
    client = make_client(tp)
    resp = client.chat([ChatMessage(Role.USER, "hi")])
    assert resp.content == "恢复了"
    assert len(tp.calls) == 2


def test_rate_limit_is_retryable(make_client) -> None:
    tp = ScriptedTransport([RateLimitError("429"), make_response("ok")])
    client = make_client(tp)
    resp = client.chat([ChatMessage(Role.USER, "hi")])
    assert resp.content == "ok"


def test_retry_exhausted_raises_api_error(make_client) -> None:
    tp = ScriptedTransport([RetryableError("x")] * 10)
    client = make_client(tp, max_retries=2)
    with pytest.raises(APIError):
        client.chat([ChatMessage(Role.USER, "hi")])
    assert len(tp.calls) == 3  # 1 + 2 retries


def test_budget_interception(config: AppConfig) -> None:
    # 预先把今日花费打满
    tracker = CostTracker(config)
    tracker.record_cost(config.daily_api_budget + 1)
    tp = ScriptedTransport([make_response()])
    client = DeepSeekClient(config=config, transport=tp, cost_tracker=tracker,
                            sleep_func=lambda _s: None)
    with pytest.raises(BudgetExceededError):
        client.chat([ChatMessage(Role.USER, "hi")])
    assert len(tp.calls) == 0  # 调用被拦截，未发出


def test_b_tier_rate_limit(make_client) -> None:
    # 制造大量 B 级调用，触发限流
    tp = ScriptedTransport([make_response() for _ in range(20)])
    client = make_client(tp)
    allowed = 0
    blocked = 0
    for _ in range(20):
        try:
            client.chat([ChatMessage(Role.USER, "hi")], call_type="simple_qa")
            allowed += 1
        except BudgetExceededError:
            blocked += 1
    assert blocked > 0  # 超过上限后被限流


def test_chat_text_with_role(make_client) -> None:
    tp = ScriptedTransport([make_response()])
    client = make_client(tp)
    client.chat_text("引导我", role=AgentRole.SOCRATIC)
    system_msg = tp.calls[0]["messages"][0]
    assert system_msg["role"] == "system"
    assert "苏格拉底" in system_msg["content"]


def test_structured_output_success(make_client) -> None:
    tp = ScriptedTransport([make_response('{"content": "题干", "answer": "2x"}')])
    client = make_client(tp)
    obj = client.chat_structured(
        [ChatMessage(Role.USER, "解析")], required_keys=["content", "answer"]
    )
    assert obj == {"content": "题干", "answer": "2x"}


def test_structured_output_json_in_code_fence(make_client) -> None:
    tp = ScriptedTransport([make_response('```json\n{"a": 1}\n```')])
    client = make_client(tp)
    obj = client.chat_structured([ChatMessage(Role.USER, "x")], required_keys=["a"])
    assert obj == {"a": 1}


def test_structured_output_retry_then_success(make_client) -> None:
    tp = ScriptedTransport([
        make_response("这不是 JSON"),
        make_response('{"content": "题干", "answer": "ok"}'),
    ])
    client = make_client(tp)
    obj = client.chat_structured([ChatMessage(Role.USER, "x")], required_keys=["content"])
    assert obj["answer"] == "ok"
    assert len(tp.calls) == 2


def test_structured_output_missing_key_retry(make_client) -> None:
    tp = ScriptedTransport([
        make_response('{"content": "题干"}'),  # 缺 answer
        make_response('{"content": "题干", "answer": "ok"}'),
    ])
    client = make_client(tp)
    obj = client.chat_structured(
        [ChatMessage(Role.USER, "x")], required_keys=["content", "answer"]
    )
    assert "answer" in obj


def test_structured_output_failure(make_client) -> None:
    tp = ScriptedTransport([make_response("乱码") for _ in range(5)])
    client = make_client(tp)
    with pytest.raises(StructuredOutputError):
        client.chat_structured([ChatMessage(Role.USER, "x")], max_parse_retries=2)


def test_structured_validator(make_client) -> None:
    tp = ScriptedTransport([make_response('{"score": 0.9}') for _ in range(3)])
    client = make_client(tp)
    obj = client.chat_structured(
        [ChatMessage(Role.USER, "x")],
        validator=lambda o: isinstance(o, dict) and o.get("score", 0) > 0.5,
    )
    assert obj["score"] == 0.9


def test_streaming(make_client) -> None:
    chunks = [
        StreamChunk(delta_content="答", delta_reasoning="思"),
        StreamChunk(delta_content="案"),
        StreamChunk(done=True, usage=Usage(prompt_tokens=10, completion_tokens=2, reasoning_tokens=5)),
    ]
    tp = ScriptedTransport(stream_chunks=chunks)
    client = make_client(tp)
    collected = list(client.stream_chat([ChatMessage(Role.USER, "hi")]))
    text = "".join(c.delta_content for c in collected)
    assert text == "答案"
    # 流式结束后应记账
    assert client.cost_monitor.total_cost() >= 0
    assert client.cost_monitor.records  # 有记账记录


def test_cache_hit(make_client) -> None:
    cache = ResponseCache()
    tp = ScriptedTransport([make_response("缓存我")])
    client = make_client(tp, cache=cache)
    msgs = [ChatMessage(Role.USER, "重复问题")]
    r1 = client.chat(msgs)
    r2 = client.chat(msgs)  # 第二次应命中缓存
    assert r1.content == r2.content == "缓存我"
    assert r2.cached is True
    assert len(tp.calls) == 1  # 只调用了一次 API
