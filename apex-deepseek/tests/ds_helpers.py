"""apex-deepseek 测试辅助（独立模块，避免相对导入问题）。"""

from __future__ import annotations

from typing import Any


def make_response(
    content: str = "好的",
    *,
    reasoning: str = "让我想想",
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
    reasoning_tokens: int = 20,
    model: str = "deepseek-reasoner",
) -> dict[str, Any]:
    """构造一个归一化的伪响应。"""
    return {
        "content": content,
        "reasoning_content": reasoning,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "completion_tokens_details": {"reasoning_tokens": reasoning_tokens},
        },
        "model": model,
        "finish_reason": "stop",
    }
