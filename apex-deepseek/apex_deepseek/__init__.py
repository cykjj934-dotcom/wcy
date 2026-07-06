"""apex-deepseek — Project Apex 教育学多智能体封装层。

DeepSeek R1 的教育学封装：苏格拉底式动态提示、认知锚定、成本价值监测、
多角色系统、结构化输出与自动重试。

典型用法::

    from apex_deepseek import DeepSeekClient, AgentRole
    client = DeepSeekClient()
    resp = client.chat_text("引导我求 x^2 的导数", role=AgentRole.SOCRATIC)
"""

from __future__ import annotations

from . import prompts
from .cache import ResponseCache, make_key
from .client import DeepSeekClient
from .cognitive_anchor import AnchorExtractor, estimate_compression
from .cost_monitor import (
    CostMonitor,
    classify_call,
    estimate_cost,
)
from .exceptions import (
    APIError,
    BudgetExceededError,
    DeepSeekError,
    RateLimitError,
    RetryableError,
    StructuredOutputError,
    TransportNotAvailableError,
)
from .models import (
    AgentRole,
    ChatMessage,
    ChatResponse,
    CognitiveAnchor,
    Problem,
    Role,
    StreamChunk,
    Usage,
    UserLearningState,
    ValueTier,
)
from .pedagogical import TeachingStrategy, adjust_hint_level, build_socratic_prompt, recommend_strategy
from .transport import HttpxTransport, ScriptedTransport, Transport

__all__ = [
    "APIError",
    "AgentRole",
    "AnchorExtractor",
    "BudgetExceededError",
    "ChatMessage",
    "ChatResponse",
    "CognitiveAnchor",
    "CostMonitor",
    "DeepSeekClient",
    "DeepSeekError",
    "HttpxTransport",
    "Problem",
    "RateLimitError",
    "ResponseCache",
    "RetryableError",
    "Role",
    "ScriptedTransport",
    "StreamChunk",
    "StructuredOutputError",
    "TeachingStrategy",
    "Transport",
    "TransportNotAvailableError",
    "Usage",
    "UserLearningState",
    "ValueTier",
    "adjust_hint_level",
    "build_socratic_prompt",
    "classify_call",
    "estimate_compression",
    "estimate_cost",
    "make_key",
    "prompts",
    "recommend_strategy",
]

__version__ = "0.1.0"
