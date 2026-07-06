"""提示词模板与传输边界测试。"""

from __future__ import annotations

import pytest

from apex_deepseek import AgentRole
from apex_deepseek.exceptions import APIError, RetryableError
from apex_deepseek.prompts import (
    anchor_block,
    build_feynman_prompt,
    build_proof_check_prompt,
    build_review_prompt,
    build_system_prompt,
    build_variant_prompt,
    get_persona,
    hint_level_instruction,
)
from apex_deepseek.transport import ScriptedTransport


def test_all_personas() -> None:
    for role in AgentRole:
        persona = get_persona(role)
        assert "高中数学" in persona


def test_build_system_prompt_with_extra() -> None:
    p = build_system_prompt(AgentRole.PROOF_CHECKER, extra="特别注意构造法")
    assert "严格教授" in p
    assert "特别注意构造法" in p


def test_anchor_block_renders_content() -> None:
    block = anchor_block({"misconceptions": ["以为可直接约分"], "agreed_conclusions": ["导数是2x"]})
    assert "认知锚定" in block
    assert "约分" in block


def test_anchor_block_empty() -> None:
    assert anchor_block({}) == ""


def test_proof_check_prompt() -> None:
    p = build_proof_check_prompt("证明√2无理", ["假设√2=p/q", "平方得2=p²/q²"], "标准解")
    assert "逻辑跳跃" in p
    assert "is_correct" in p  # 要求 JSON 输出
    assert "1. 假设" in p


def test_variant_prompt() -> None:
    p = build_variant_prompt("求导数题", count=2, difficulty_delta=0.2)
    assert "2 道变式题" in p
    assert "提高难度" in p
    assert "trap" in p


def test_variant_prompt_easier() -> None:
    p = build_variant_prompt("题", difficulty_delta=-0.5, keep_knowledge=False)
    assert "降低难度" in p
    assert "拓展" in p


def test_feynman_prompt() -> None:
    p = build_feynman_prompt("题目", "我的讲解")
    assert "费曼" in p
    assert "understanding_level" in p


def test_review_prompt() -> None:
    p = build_review_prompt("weekly", {"做题数": 50, "正确率": "82%"})
    assert "本周" in p
    assert "做题数" in p
    p2 = build_review_prompt("monthly", {"做题数": 200})
    assert "本月" in p2


def test_hint_level_instruction_clamped() -> None:
    assert hint_level_instruction(0) == hint_level_instruction(1)
    assert hint_level_instruction(99) == hint_level_instruction(5)


# ---- transport 边界 ----


def test_scripted_transport_exhausted() -> None:
    tp = ScriptedTransport([])
    with pytest.raises(APIError):
        tp.complete({})


def test_scripted_transport_stream_exception() -> None:
    tp = ScriptedTransport(stream_chunks=[RetryableError("断流")])
    with pytest.raises(RetryableError):
        list(tp.stream({}))
