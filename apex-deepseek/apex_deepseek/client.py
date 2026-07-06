"""DeepSeek R1 客户端：重试、流式、结构化输出、用量统计与预算拦截。"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Iterator, Sequence

from apex_config import AppConfig, CostTracker, get_config
from apex_logger import APIAuditor, get_logger

from .cache import ResponseCache, make_key
from .cost_monitor import CostMonitor, classify_call, estimate_cost
from .exceptions import (
    APIError,
    BudgetExceededError,
    RetryableError,
    StructuredOutputError,
)
from .models import AgentRole, ChatMessage, ChatResponse, Role, StreamChunk, Usage
from .prompts.base import build_system_prompt
from .transport import HttpxTransport, Transport

_logger = get_logger("apex.deepseek")


class DeepSeekClient:
    """DeepSeek R1 的教育学封装客户端。

    Examples:
        >>> from apex_deepseek.transport import ScriptedTransport
        >>> from apex_config import AppConfig
        >>> import tempfile, pathlib
        >>> cfg = AppConfig(data_dir=pathlib.Path(tempfile.mkdtemp()))
        >>> tp = ScriptedTransport([{"content": "你好", "reasoning_content": "思考",
        ...     "usage": {"prompt_tokens": 5, "completion_tokens": 3}, "model": "deepseek-reasoner"}])
        >>> client = DeepSeekClient(config=cfg, transport=tp)
        >>> client.chat_text("在吗").content
        '你好'
    """

    def __init__(
        self,
        *,
        config: AppConfig | None = None,
        transport: Transport | None = None,
        cost_tracker: CostTracker | None = None,
        auditor: APIAuditor | None = None,
        cost_monitor: CostMonitor | None = None,
        cache: ResponseCache | None = None,
        max_retries: int | None = None,
        retry_base_delay: float = 0.5,
        sleep_func: Callable[[float], None] = time.sleep,
        db: Any = None,  # 可选：数据库实例，用于持久化 api_usage 表
    ) -> None:
        """
        Args:
            config: 应用配置；缺省取全局单例。
            transport: 传输层；缺省根据 config 构建真实 httpx 传输。
            cost_tracker / auditor / cost_monitor / cache: 可注入的依赖。
            max_retries: 最大重试次数；缺省取 config。
            retry_base_delay: 重试基础间隔（秒），按次指数增长。
            sleep_func: 休眠函数（测试可注入空实现）。
        """
        self.config = config or get_config()
        self._transport = transport or HttpxTransport(
            base_url=self.config.deepseek_base_url,
            api_key=self.config.deepseek_api_key,
            timeout=self.config.deepseek_timeout,
        )
        self._cost_tracker = cost_tracker or CostTracker(self.config)
        self._auditor = auditor or APIAuditor(audit_dir=self.config.data_dir / "logs")
        self.cost_monitor = cost_monitor or CostMonitor()
        self._cache = cache
        self._max_retries = (
            max_retries if max_retries is not None else self.config.deepseek_max_retries
        )
        self._retry_base_delay = retry_base_delay
        self._sleep = sleep_func
        # 保护计费/审计/预算等共享状态，使客户端可在并发批量解析中安全复用。
        self._account_lock = threading.Lock()
        self._db = db  # 可选数据库实例，用于写入 api_usage 表

    # ---- 公共 API ----

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        call_type: str = "socratic",
        temperature: float = 0.7,
        use_cache: bool = True,
        extra_params: dict[str, Any] | None = None,
        xp_gained: int = 0,
    ) -> ChatResponse:
        """发起一次（非流式）对话。

        Args:
            messages: 消息列表。
            call_type: 调用类型（用于价值分级与限流）。
            temperature: 采样温度。
            use_cache: 是否使用缓存。
            extra_params: 透传给 API 的额外参数。
            xp_gained: 本次调用关联的学习收益（用于成本效率统计）。

        Returns:
            :class:`ChatResponse`。

        Raises:
            BudgetExceededError: 预算超支或 B 级调用被限流。
            APIError / RetryableError: API 调用失败。
        """
        messages = list(messages)
        self._guard_budget(call_type)

        key = None
        if use_cache and self._cache is not None:
            key = make_key(messages, self.config.deepseek_model, temperature=temperature)
            cached = self._cache.get(key)
            if cached is not None:
                _logger.info("缓存命中：%s", call_type)
                return cached

        payload = self._build_payload(messages, temperature, extra_params)
        raw = self._with_retry(lambda: self._transport.complete(payload))
        response = self._finalize_response(raw, call_type, xp_gained)

        if key is not None and self._cache is not None:
            self._cache.set(key, response)
        return response

    def chat_text(
        self,
        prompt: str,
        *,
        role: AgentRole | None = None,
        system: str | None = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """便捷方法：用一段用户文本发起对话，可指定角色或系统提示。"""
        messages: list[ChatMessage] = []
        if system:
            messages.append(ChatMessage(Role.SYSTEM, system))
        elif role is not None:
            messages.append(ChatMessage(Role.SYSTEM, build_system_prompt(role)))
        messages.append(ChatMessage(Role.USER, prompt))
        return self.chat(messages, **kwargs)

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        call_type: str = "socratic",
        temperature: float = 0.7,
        extra_params: dict[str, Any] | None = None,
        xp_gained: int = 0,
    ) -> Iterator[StreamChunk]:
        """流式对话，逐片产出 :class:`StreamChunk`。

        最后一片（含 usage）会触发用量统计与计费。
        """
        messages = list(messages)
        self._guard_budget(call_type)
        payload = self._build_payload(messages, temperature, extra_params)

        final_usage: Usage | None = None
        for chunk in self._transport.stream(payload):
            if chunk.usage is not None:
                final_usage = chunk.usage
            yield chunk

        usage = final_usage or Usage()
        self._account(usage, call_type, xp_gained, request=_first_user(messages))

    def chat_structured(
        self,
        messages: Sequence[ChatMessage],
        *,
        required_keys: Sequence[str] = (),
        call_type: str = "question_parse",
        temperature: float = 0.2,
        max_parse_retries: int = 2,
        validator: Callable[[Any], bool] | None = None,
    ) -> Any:
        """结构化输出：要求模型返回 JSON，解析并校验，失败自动重试。

        Args:
            messages: 消息列表（提示词应说明 JSON 结构）。
            required_keys: 顶层必须包含的键（对 dict 校验）。
            call_type: 调用类型。
            temperature: 采样温度（结构化建议低温）。
            max_parse_retries: 解析失败的最大重试次数。
            validator: 自定义校验函数，返回 False 视为不合格。

        Returns:
            解析后的对象（dict 或 list）。

        Raises:
            StructuredOutputError: 多次重试后仍无法得到合法结构。
        """
        msgs = list(messages)
        last_error = ""
        for attempt in range(max_parse_retries + 1):
            response = self.chat(
                msgs, call_type=call_type, temperature=temperature, use_cache=False,
                extra_params={"response_format": {"type": "json_object"}},
            )
            try:
                obj = _extract_json(response.content)
            except ValueError as exc:
                last_error = str(exc)
                msgs = list(messages) + [
                    ChatMessage(Role.USER, "上次输出不是合法 JSON，请只输出合法 JSON，不要任何多余文字。")
                ]
                continue

            if required_keys and isinstance(obj, dict):
                missing = [k for k in required_keys if k not in obj]
                if missing:
                    last_error = f"缺少字段 {missing}"
                    msgs = list(messages) + [
                        ChatMessage(Role.USER, f"上次输出缺少字段 {missing}，请补全后重新输出 JSON。")
                    ]
                    continue
            if validator is not None and not validator(obj):
                last_error = "未通过自定义校验"
                continue
            return obj

        raise StructuredOutputError(
            f"结构化输出失败（已重试 {max_parse_retries} 次）：{last_error}。\n"
            f"修复建议：检查提示词是否清晰约定了 JSON 结构。"
        )

    # ---- 内部 ----

    def _build_payload(
        self,
        messages: list[ChatMessage],
        temperature: float,
        extra_params: dict[str, Any] | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.deepseek_model,
            "messages": [m.to_dict() for m in messages],
            "temperature": temperature,
        }
        if extra_params:
            payload.update(extra_params)
        return payload

    def _with_retry(self, fn: Callable[[], Any]) -> Any:
        attempt = 0
        while True:
            try:
                return fn()
            except RetryableError as exc:
                attempt += 1
                if attempt > self._max_retries:
                    raise APIError(
                        f"重试 {self._max_retries} 次后仍失败：{exc}。\n"
                        f"修复建议：检查网络与 API Key，或稍后再试。"
                    ) from exc
                delay = self._retry_base_delay * (2 ** (attempt - 1))
                _logger.warning("第 %d 次重试（%.1fs 后）：%s", attempt, delay, exc)
                self._sleep(delay)

    def _finalize_response(
        self, raw: dict[str, Any], call_type: str, xp_gained: int
    ) -> ChatResponse:
        usage = Usage.from_dict(raw.get("usage"))
        cost = estimate_cost(usage)
        response = ChatResponse(
            content=raw.get("content", ""),
            reasoning_content=raw.get("reasoning_content", ""),
            usage=usage,
            model=raw.get("model", self.config.deepseek_model),
            finish_reason=raw.get("finish_reason", "stop"),
            cost=cost,
            tier=classify_call(call_type),
        )
        self._account(usage, call_type, xp_gained, request="", cost=cost)
        return response

    def _account(
        self,
        usage: Usage,
        call_type: str,
        xp_gained: int,
        *,
        request: str = "",
        cost: float | None = None,
    ) -> None:
        """统一计费 + 审计 + 价值监测 + DB 持久化（线程安全）。"""
        cost = estimate_cost(usage) if cost is None else cost
        with self._account_lock:
            self._cost_tracker.record_cost(cost)
            self.cost_monitor.record(call_type, cost, usage.total_tokens, xp_gained=xp_gained)
            self._auditor.record(
                model=self.config.deepseek_model,
                tokens_in=usage.prompt_tokens,
                tokens_out=usage.completion_tokens,
                reasoning_tokens=usage.reasoning_tokens,
                cost=cost,
                request_content=request,
            )
            # 持久化到 api_usage 表（可选，db 为 None 时跳过）
            if self._db is not None:
                try:
                    from apex_db.crud.reviews import record_api_usage
                    from datetime import date
                    record_api_usage(
                        self._db,
                        date.today().isoformat(),
                        self.config.deepseek_model,
                        calls=1,
                        tokens_in=usage.prompt_tokens,
                        tokens_out=usage.completion_tokens,
                        reasoning_tokens=usage.reasoning_tokens,
                        cost=cost,
                    )
                except Exception:  # noqa: BLE001
                    pass  # DB 写入失败不影响核心功能

    def _guard_budget(self, call_type: str) -> None:
        """预算与限流拦截。"""
        if self._cost_tracker.is_over_budget():
            raise BudgetExceededError(
                "今日/本月 API 预算已超支，调用被拦截。\n"
                "修复建议：等待预算重置，或在配置中调高预算上限。"
            )
        if not self.cost_monitor.can_call(call_type):
            raise BudgetExceededError(
                f"低价值调用（{call_type}）已达频率上限，被限流。\n"
                "修复建议：优先使用本地计算或缓存，把预算留给高价值调用。"
            )


def _extract_json(text: str) -> Any:
    """从模型输出中提取 JSON（容忍 ```json 代码块包裹）。"""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # 去掉 ```json ... ``` 围栏
        cleaned = cleaned.split("```", 2)[1] if cleaned.count("```") >= 2 else cleaned
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        # 尝试截取首个 { 到末个 } 或 [ ... ]
        for open_c, close_c in (("{", "}"), ("[", "]")):
            start = cleaned.find(open_c)
            end = cleaned.rfind(close_c)
            if start != -1 and end > start:
                try:
                    return json.loads(cleaned[start : end + 1])
                except json.JSONDecodeError:
                    continue
        raise ValueError(f"无法解析 JSON：{exc}") from exc


def _first_user(messages: list[ChatMessage]) -> str:
    for m in messages:
        if m.role is Role.USER:
            return m.content
    return ""
