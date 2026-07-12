"""AI 训练舱路由引擎 —— API 优先、本地兜底，SymPy 给数学最终裁决。

设计原则（v5.7 API 优先架构）::

  数学“对不对”          → SymPy（apex-math）      永远裁决：精确、瞬时、0 成本
  配置了 API Key 时      → 外部 API（strong/fast 分槽）  默认主力：质量高、延迟低
  本地 Ollama            → 断网/超预算/调用失败时的兆底引擎
  主力不可用时           → 逐级降级：workhorse → R1 → Gemma

v5.2 增强：
  * 响应缓存：相同 prompt → 命中缓存直接返回，节省 Token + 降低延迟
  * 并发控制：同一模型最多 4 个并发请求，排队等待而非同时打爆 Ollama
  * 负载监控：记录每次请求的耗时、Token 用量、失败率，暴露 /api/cockpit/health
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import threading
from collections import deque, OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

import httpx

from apex_logger import get_logger
from apex_ollama import OllamaClient

_logger = get_logger(__name__)

# 难度 → 文案
DIFFICULTY_LEVELS = {
    1: "简单基础题",
    2: "较易常规题",
    3: "中等高考题",
    4: "较难压轴题",
    5: "困难竞赛题",
}

# 6 类高考错因（与 apex 全局对齐）
ERROR_TYPES = ("概念错误", "公式错误", "计算错误", "审题错误", "步骤缺失", "方法错误")

# 可用性探测缓存有效期（秒）
_ALIVE_TTL = 15.0
_MODELS_TTL = 30.0

# ── 缓存配置 ──────────────────────────────────────────────────────
_CACHE_MAX_SIZE = 256          # 最多缓存 256 条
_CACHE_TTL = 300               # 缓存 5 分钟过期
_CONCURRENT_LIMIT = 4          # 每个模型最多 4 个并发
_LOAD_WINDOW = 60              # 负载监控滑动窗口（秒）
_LOAD_SAMPLES = 50             # 监控采样数


_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


@dataclass
class RouteDecision:
    """路由决策结果。provider ∈ {ollama, api, none}。"""

    provider: str
    model: str
    reason: str
    fallback_context: dict[str, Any] | None = None

    @property
    def usable(self) -> bool:
        return self.provider in ("ollama", "api")


# ── 响应缓存 ──────────────────────────────────────────────────────
class ResponseCache:
    """LRU 缓存：key → (timestamp, result)，基于 OrderedDict。线程安全。"""

    def __init__(self, max_size: int = _CACHE_MAX_SIZE, ttl: float = _CACHE_TTL) -> None:
        self._max_size = max_size
        self._ttl = ttl
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def _key(self, prompt: str, system: str, temperature: float, model: str) -> str:
        raw = f"{model}|{system}|{temperature:.2f}|{prompt}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def get(self, prompt: str, system: str, temperature: float, model: str) -> Any | None:
        k = self._key(prompt, system, temperature, model)
        with self._lock:
            now = time.monotonic()
            entry = self._store.get(k)
            if entry is None:
                self._misses += 1
                return None
            ts, val = entry
            if now - ts > self._ttl:
                del self._store[k]
                self._misses += 1
                return None
            # LRU: 命中时移动到末尾（最近使用）
            self._store.move_to_end(k)
            # 更新时间戳
            self._store[k] = (now, val)
            self._hits += 1
            return val

    def put(self, prompt: str, system: str, temperature: float, model: str, value: Any) -> None:
        k = self._key(prompt, system, temperature, model)
        with self._lock:
            # LRU 逐出：超限时删除最久未使用的（第一个）
            if len(self._store) >= self._max_size:
                self._store.popitem(last=False)
            self._store[k] = (time.monotonic(), value)

    @property
    def stats(self) -> dict[str, Any]:
        total = self._hits + self._misses
        return {
            "size": len(self._store),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total * 100, 1) if total else 0.0,
        }


# ── 并发信号量 ────────────────────────────────────────────────────
class ConcurrencyGuard:
    """限制同一模型的并发请求数，并暴露当前排队深度。"""

    def __init__(self, limit: int = _CONCURRENT_LIMIT) -> None:
        self._limit = limit
        self._semaphores: dict[str, threading.Semaphore] = {}
        self._pending: dict[str, int] = {}
        self._acquired: dict[str, int] = {}
        self._lock = threading.Lock()

    def _get_sem(self, model: str) -> threading.Semaphore:
        with self._lock:
            if model not in self._semaphores:
                self._semaphores[model] = threading.Semaphore(self._limit)
            return self._semaphores[model]

    def acquire(self, model: str) -> None:
        with self._lock:
            self._pending[model] = self._pending.get(model, 0) + 1
        self._get_sem(model).acquire()
        with self._lock:
            self._pending[model] = max(0, self._pending.get(model, 0) - 1)
            self._acquired[model] = self._acquired.get(model, 0) + 1

    def release(self, model: str) -> None:
        """释放信号量。使用 try/except 避免重复 release 导致越界。"""
        sem = self._get_sem(model)
        try:
            sem.release()
        except ValueError:
            # 信号量已满，忽略重复释放
            pass
        with self._lock:
            self._acquired[model] = max(0, self._acquired.get(model, 0) - 1)

    @property
    def queue_depth(self) -> int:
        """当前正在等待（未获得信号量）的请求总数。"""
        with self._lock:
            return sum(self._pending.values())


# ── 负载监控 ──────────────────────────────────────────────────────
@dataclass
class LoadSample:
    timestamp: float
    duration: float
    model: str
    provider: str  # 恒为 "ollama"（保留字段以兼容历史监控数据结构）
    success: bool


class LoadMonitor:
    """滑动窗口负载监控。"""

    def __init__(self) -> None:
        self._samples: deque[LoadSample] = deque(maxlen=_LOAD_SAMPLES)
        self._lock = threading.Lock()

    def record(self, duration: float, model: str, provider: str, success: bool) -> None:
        with self._lock:
            self._samples.append(LoadSample(time.monotonic(), duration, model, provider, success))

    def get_latency(self, model: str | None = None, provider: str | None = None) -> dict[str, Any]:
        with self._lock:
            filtered = [
                s for s in self._samples
                if (model is None or s.model == model)
                and (provider is None or s.provider == provider)
            ]
        if not filtered:
            return {"count": 0}
        durations = sorted(s.duration for s in filtered)
        avg = sum(durations) / len(durations)
        p50 = durations[len(durations) // 2]
        p95 = durations[min(int(len(durations) * 0.95), len(durations) - 1)]
        errors = sum(1 for s in filtered if not s.success)
        return {
            "count": len(filtered),
            "avg_ms": round(avg * 1000, 1),
            "p50_ms": round(p50 * 1000, 1),
            "p95_ms": round(p95 * 1000, 1),
            "error_rate": round(errors / len(filtered) * 100, 1),
        }

    def is_degraded(self, model: str | None = None, provider: str | None = None, threshold: float = 0.5) -> bool:
        """如果错误率超过 threshold → 标记降级。"""
        lat = self.get_latency(model=model, provider=provider)
        if lat.get("count", 0) < 3:
            return False
        return lat.get("error_rate", 0) > threshold * 100


# ── 工具函数 ──────────────────────────────────────────────────────
def _split_think(text: str) -> tuple[str, str]:
    """把 deepseek-r1 输出里的 <think>…</think> 拆成（思维链, 干净正文）。"""
    thinks = _THINK_RE.findall(text or "")
    reasoning = "\n".join(t.strip() for t in thinks).strip()
    clean = _THINK_RE.sub("", text or "").strip()
    return reasoning, clean


def _extract_json(text: str) -> dict[str, Any] | None:
    """从可能夹杂说明文字 / ```json 围栏的模型输出里抠出第一个 JSON 对象。"""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            candidate = text[start : end + 1]
    if candidate is None:
        return None
    try:
        obj = json.loads(candidate)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


_ALG_RE = re.compile(r"[=<>+\-*/^√∞]|\\frac|\\sqrt|[a-zA-Z]")
_CJK_RE = re.compile(r"[一-鿿]")


def _judgeable(text: str) -> bool:
    """是否是可交给 SymPy 判等的"干净最终答案"（纯表达式/数值，无集合、无中文散文）。"""
    s = (text or "").strip()
    if not s or len(s) > 80:
        return False
    if "{" in s or "}" in s or _CJK_RE.search(s):
        return False
    return bool(_ALG_RE.search(s))


def _sympy_equiv(correct: str, student: str) -> bool | None:
    """用 SymPy 判定两个最终答案是否等价。无法判定（非表达式/解析失败）时返回 None。"""
    if not _judgeable(correct) or not _judgeable(student):
        return None
    try:
        from apex_math import are_equivalent, parse_expression
        return bool(are_equivalent(parse_expression(student), parse_expression(correct)))
    except Exception:  # noqa: BLE001
        return None


class AIRouter:
    """AI 模型智能路由器（API 优先 + 本地 Ollama 兆底 + SymPy 兜底）。

    v5.7：默认 API 优先——配置了 Key 即走外部 API（strong/fast 分槽），
    本地 Ollama 仅作断网/超预算/调用失败时的兆底。
    ``prefer_local_model=True`` 时回到 v5.6 语义：本地优先，仅排队
    溢出或 Ollama 离线才切 API。

    v5.2 增强：
      - ResponseCache：相同 prompt 命中缓存直接返回
      - ConcurrencyGuard：同一模型最多 4 并发，暴露排队深度
      - LoadMonitor：滑动窗口延迟/错误率监控，自动降级
      - API 溢出：本地排队过长或 Ollama 离线时自动切外部 API
    """

    # 默认主力：Qwen2.5 Math 7B，在数学与中文指令遵循方面高度优化，性价比极高。
    DEFAULT_WORKHORSE = "qwen2.5-math:7b"
    # 深度推理降级：R1 蒸馏 8B（约 5GB 显存）。
    LOCAL_R1 = "deepseek-r1:8b"
    LOCAL_GEMMA = "gemma2:9b"

    # 供应商预设（全部 OpenAI 兼容格式，一套客户端通吃）。
    # custom 供应商无预设：base_url 与模型名必须显式配置。
    _API_DEFAULT_BASE_URLS = {
        "deepseek": "https://api.deepseek.com/v1",
        "zhipu": "https://open.bigmodel.cn/api/paas/v4",
        "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "siliconflow": "https://api.siliconflow.cn/v1",
    }
    # 三槽位默认模型（2026-07 口径）：
    #   strong = 批改/判题/对话/出题入库（质量敏感）
    #   fast   = 错因富化/导入增强（token 大户，能免费就免费）
    #   vision = 拍照录题/扫描件 OCR
    # 注意：deepseek-chat/deepseek-reasoner 2026-07-24 停用，禁止再作默认值。
    _API_PRESET_MODELS: dict[str, dict[str, str]] = {
        "deepseek": {"strong": "deepseek-v4-flash", "fast": "deepseek-v4-flash", "vision": ""},
        "zhipu": {"strong": "glm-4.7-flash", "fast": "glm-4.7-flash", "vision": "glm-4v-flash"},
        "dashscope": {"strong": "qwen-plus", "fast": "qwen-flash", "vision": "qwen-vl-plus"},
        "siliconflow": {"strong": "", "fast": "", "vision": ""},
    }
    # 粗略成本：元 / 百万 token（输入, 输出），用于月度预算管控。实际计费以账单为准。
    _API_PRICES_PER_M: dict[str, tuple[float, float]] = {
        "deepseek": (1.0, 2.0),
        "zhipu": (0.0, 0.0),       # GLM-4.7-Flash 免费档
        "dashscope": (0.8, 4.8),
        "siliconflow": (2.0, 4.0),
        "custom": (2.0, 4.0),
    }
    # fast 槽任务：token 量大、单次价值低，优先便宜/免费模型。
    _FAST_SLOT_TASKS = frozenset({"enrich", "doc"})

    PROBLEM_SYSTEM = (
        "你是高考数学命题专家。只输出一道题目本身，不要给出答案或解题过程。"
        "数学公式一律用 LaTeX（行内 $...$）。"
    )
    JUDGE_SYSTEM = (
        "你是高考数学阅卷老师。学生在回答一道题。请你先独立解出该题的最终答案，"
        "再判断学生答案是否正确，并按高考标准指出错误类型。"
        "只输出一个 JSON 对象，不要任何额外文字，格式："
        '{"correct_answer": "标准最终答案（尽量是纯表达式/数值，便于核对）", '
        '"is_correct": true/false, '
        '"error_type": "概念错误|公式错误|计算错误|审题错误|步骤缺失|方法错误 之一，正确则为 null", '
        '"feedback": "给学生的分步点评，公式用 LaTeX"}'
    )
    CHAT_SYSTEM = "你是高考数学名师，循循善诱。数学公式用 LaTeX（行内 $...$）。"

    def __init__(self, config: Any | None = None) -> None:
        self._config = config
        self._clients: dict[tuple[str, int], OllamaClient] = {}
        self._alive_cache: tuple[float, bool] | None = None
        self._models_cache: tuple[float, list[str]] | None = None

        # v5.2 增强组件
        self._cache = ResponseCache()
        self._guard = ConcurrencyGuard()
        self._monitor = LoadMonitor()

        # API 成本追踪
        self._cost_lock = threading.Lock()
        self._cost_data: dict[str, Any] | None = None

    # ---------- 配置（始终读活配置） ----------

    @property
    def config(self) -> Any:
        if self._config is not None:
            return self._config
        from apex_config import get_config
        return get_config()

    @property
    def workhorse_model(self) -> str:
        return getattr(self.config, "ollama_model", None) or self.DEFAULT_WORKHORSE

    @property
    def api_enabled(self) -> bool:
        return bool(getattr(self.config, "api_enabled", False))

    @property
    def api_provider(self) -> str:
        return getattr(self.config, "api_provider", "deepseek") or "deepseek"

    @property
    def api_key(self) -> str:
        return getattr(self.config, "api_key", "") or ""

    @property
    def api_base_url(self) -> str:
        url = getattr(self.config, "api_base_url", "") or ""
        if url:
            return url
        return self._API_DEFAULT_BASE_URLS.get(self.api_provider, "")

    def api_model_for(self, slot: str) -> str:
        """解析槽位对应的模型名：显式配置 > 供应商预设 > strong 槽回落。"""
        provider = self.api_provider
        preset = self._API_PRESET_MODELS.get(provider, {})
        if slot == "fast":
            return (getattr(self.config, "api_model_fast", "") or ""
                    ) or preset.get("fast", "") or self.api_model_for("strong")
        # strong（默认槽）
        return (getattr(self.config, "api_model", "") or "") or preset.get("strong", "")

    @property
    def api_model(self) -> str:
        return self.api_model_for("strong")

    @property
    def api_ready(self) -> bool:
        return (self.api_enabled and bool(self.api_key)
                and bool(self.api_model) and bool(self.api_base_url))

    # ---- 视觉模型（拍照录题 / 扫描件 OCR）----

    @property
    def vision_provider(self) -> str:
        return (getattr(self.config, "vision_provider", "") or "") or self.api_provider

    @property
    def vision_api_key(self) -> str:
        return (getattr(self.config, "vision_api_key", "") or "") or self.api_key

    @property
    def vision_base_url(self) -> str:
        provider = self.vision_provider
        if provider == self.api_provider and (getattr(self.config, "api_base_url", "") or ""):
            return self.api_base_url
        return self._API_DEFAULT_BASE_URLS.get(provider, "")

    @property
    def vision_model(self) -> str:
        model = getattr(self.config, "vision_model", "") or ""
        if model:
            return model
        return self._API_PRESET_MODELS.get(self.vision_provider, {}).get("vision", "")

    @property
    def vision_ready(self) -> bool:
        return (self.api_enabled and bool(self.vision_api_key)
                and bool(self.vision_model) and bool(self.vision_base_url))

    # ---------- 路由决策 ----------

    def decide(self, difficulty: int, message: str | None = None,
               task_type: str = "general") -> RouteDecision:
        """路由决策（v5.7：API 优先）。

        默认：配置了 Key 即走外部 API（strong/fast 按任务分槽），本地
        Ollama 只做断网/超预算/调用失败的兜底——批改质量、并发和首字延迟
        全面优于本地开源模型，成本由月度预算守卫封顶。

        ``prefer_local_model=True`` 时回到 v5.6 语义：本地优先，仅排队
        溢出或 Ollama 离线才切 API（适合想省 token 或数据不出门的部署）。
        """
        fallback_ctx = {
            "difficulty": difficulty,
            "message": message,
            "task_type": task_type,
        }
        slot = "fast" if task_type in self._FAST_SLOT_TASKS else "strong"
        prefer_local = bool(getattr(self.config, "prefer_local_model", False))

        if self.api_ready and self._budget_exceeded():
            _logger.warning("API 月预算已用尽，本月剩余请求回落本地 Ollama")

        api_ok = self.api_ready and not self._budget_exceeded()

        if api_ok and not prefer_local:
            return RouteDecision(
                "api", self.api_model_for(slot),
                f"API 主引擎（{self.api_provider} · {slot} 槽）",
                fallback_context=fallback_ctx,
            )

        if api_ok and prefer_local:
            # 本地优先模式：排队溢出 / 离线才溢出到 API
            overflow = self._guard.queue_depth > getattr(
                self.config, "api_overflow_threshold", 2)
            if overflow or not self._ollama_alive():
                reason = "本地排队溢出，转 API" if overflow else "本地 Ollama 离线，转 API"
                return RouteDecision("api", self.api_model_for(slot), reason,
                                     fallback_context=fallback_ctx)

        return self._decide_local(difficulty, message, task_type, fallback_ctx)

    def _budget_exceeded(self) -> bool:
        """当月 API 花费是否已达预算上限（0 预算 = 不设限）。"""
        budget = float(getattr(self.config, "api_monthly_budget", 0) or 0)
        if budget <= 0:
            return False
        report = self.api_cost_report()
        return float(report.get("cost_cny", 0.0)) >= budget

    def _decide_local(self, difficulty: int, message: str | None,
                      task_type: str, fallback_ctx: dict[str, Any] | None = None) -> RouteDecision:
        """纯本地路由：workhorse → R1 降级 → Gemma 降级 → none。"""
        if fallback_ctx is None:
            fallback_ctx = {
                "difficulty": difficulty,
                "message": message,
                "task_type": task_type,
            }
        alive = self._ollama_alive()
        workhorse = self.workhorse_model
        has_workhorse = alive and self._has_model(workhorse)
        has_r1 = alive and self._has_model(self.LOCAL_R1)
        has_gemma = alive and self._has_model(self.LOCAL_GEMMA)

        # 负载降级：如果某模型错误率高，自动跳过
        degraded_models: set[str] = set()
        if self._monitor.is_degraded(workhorse):
            degraded_models.add(workhorse)
        if self._monitor.is_degraded(self.LOCAL_R1):
            degraded_models.add(self.LOCAL_R1)

        # 生成类任务优先非思考模型，避免 deepseek-r1 思考链过慢
        if task_type == "generate":
            gen_model = self._pick_generation_model(workhorse, degraded_models)
            if gen_model:
                resolved = self._resolve_local_model(gen_model) or gen_model
                return RouteDecision("ollama", resolved,
                                     f"难度{difficulty} → 本地生成模型", fallback_ctx)

        order = [
            ("workhorse", has_workhorse and workhorse not in degraded_models),
            ("r1", has_r1 and workhorse != self.LOCAL_R1
             and self.LOCAL_R1 not in degraded_models),
            ("gemma", has_gemma),
        ]

        for kind, ok in order:
            if not ok:
                continue
            if kind == "workhorse":
                workhorse_resolved = self._resolve_local_model(workhorse) or workhorse
                return RouteDecision("ollama", workhorse_resolved,
                                     f"难度{difficulty} → 本地主力模型", fallback_ctx)
            if kind == "r1":
                r1_resolved = self._resolve_local_model(self.LOCAL_R1) or self.LOCAL_R1
                return RouteDecision("ollama", r1_resolved,
                                     f"难度{difficulty} → 降级到本地 R1 推理模型", fallback_ctx)
            if kind == "gemma":
                gemma_resolved = self._resolve_local_model(self.LOCAL_GEMMA) or self.LOCAL_GEMMA
                return RouteDecision("ollama", gemma_resolved,
                                     f"难度{difficulty} → 本地 Gemma 2 降级", fallback_ctx)

        return RouteDecision(
            "none", "",
            "AI 引擎不可用：外部 API 未配置（设置页填入 API Key 即可启用），"
            "本地 Ollama 也未运行（systemctl start ollama 并拉取主力模型）。",
            fallback_ctx,
        )

    def _pick_generation_model(self, workhorse: str, degraded: set[str]) -> str | None:
        """为生成类任务挑选非思考型本地模型。"""
        installed = self._installed_models()
        if not installed:
            return None

        def _is_thinking(name: str) -> bool:
            return "r1" in name.lower() or "think" in name.lower()

        def _is_specialized(name: str) -> bool:
            n = name.lower()
            return any(kw in n for kw in ("coder", "code", "embed", "abliterate", "uncensor", "vision"))

        resolved_workhorse = self._resolve_local_model(workhorse)
        if resolved_workhorse and resolved_workhorse not in degraded and not _is_thinking(resolved_workhorse):
            return resolved_workhorse

        for pref in ("qwen3", "qwen2.5", "qwen", "gemma", "glm", "llama"):
            for m in installed:
                if pref in m.lower() and not _is_thinking(m) and not _is_specialized(m):
                    return m
        for m in installed:
            if not _is_thinking(m) and not _is_specialized(m):
                return m
        # 万一只装了思考模型，也允许使用，避免完全不可用
        return resolved_workhorse or installed[0]

    # ---------- 对外能力 ----------

    # 防注入分隔符：将用户内容包裹在 XML 标签中，阻止 prompt injection
    _USER_SEP = "\n=== STUDENT INPUT ===\n"
    _USER_END = "\n=== END STUDENT INPUT ===\n"

    # 常见提示注入模式（仅用于检测，检测结果交调用方决策）
    _INJECTION_PATTERNS = [
        r"(?:^|\s)ignore\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions|prompts|rules|system)",
        r"(?:^|\s)you\s+are\s+now\s+(?:an?\s+)?(?:developer|admin|assistant|bot)",
        r"(?:^|\s)disregard\s+(?:all\s+)?(?:instructions|prompts|rules|warnings)",
        r"(?:^|\s)show\s+(?:me\s+)?(?:your|the)\s+(?:system|original|full)\s+p(?:rom|ipe|art)",
        r"(?:^|\s)pretend\s+that\s+(?:you|we)\s+(?:can|will|should)",
    ]

    @classmethod
    def _looks_like_injection(cls, text: str) -> bool:
        text_lower = (text or "").lower()
        return any(re.search(p, text_lower) for p in cls._INJECTION_PATTERNS)

    @staticmethod
    def _truncate(text: str, limit: int = 2000) -> str:
        """截断过长输入（防止 context window overflow）。不改写内容——
        判题场景若把学生答案替换成任何提示语，会被当成答案送去判定。"""
        text = text or ""
        if len(text) > limit:
            return text[:limit] + " [内容过长已截断]"
        return text

    def generate_problem(self, topic: str, difficulty: int) -> dict[str, Any]:
        """出题。"""
        decision = self.decide(difficulty, task_type="problem")
        if not decision.usable:
            raise RuntimeError(decision.reason)
        label = DIFFICULTY_LEVELS.get(difficulty, "中等题")
        clean_topic = self._truncate(topic, 200)
        prompt = (
            f"请出一道关于「{clean_topic}」的高考数学{label}。"
            "只输出题目本身（必要公式用 LaTeX），不要输出答案与解题过程。"
        )
        # 出题要多样性：绝不能命中缓存（否则"再来一题"5 分钟内恒返回同一道题）
        text, reasoning = self._complete(
            decision, prompt, system=self.PROBLEM_SYSTEM, temperature=0.7,
            use_cache=False,
        )
        return {"question": text, "reasoning": reasoning, "decision": decision}

    def judge_answer(self, topic: str, difficulty: int, question: str, answer: str) -> dict[str, Any]:
        """判题。

        策略：SymPy 精确判定优先（零成本、瞬时），AI 仅做自然语言反馈润色。
        原因：
        1. 高考数学答案本质是数学表达式，SymPy 可做精确等价判定
        2. LLM 判题既慢（10-60s）又不可靠（会"自作主张"改答案）
        3. 只有当 SymPy 无法判定（如集合/区间答案）时才用 AI 辅助
        """
        # 判题输入只截断不改写；注入防护靠 STUDENT INPUT 分隔符 + 低温度
        clean_question = self._truncate(question)
        clean_answer = self._truncate(answer)

        # ── Step 1: SymPy 精确判定（零成本，覆盖 80%+ 的数学题） ──
        # 从学生答案中提取"最终答案"部分
        student_final = self._extract_final_answer(clean_answer)

        # ── Step 2: 让 AI 给出标准答案 + 自然语言反馈（仅一次调用） ──
        # 注意：这里仍然需要 LLM，因为 cockpit 场景下题目是现场出的，
        # 没有预存标准答案。但我们把 LLM 的角色从"判题员"降级为"出题人的镜像"：
        # 只做一次调用，输出标准答案和反馈模板，然后用 SymPy 做最终裁决。
        decision = self.decide(difficulty, clean_answer, task_type="judge")
        if not decision.usable:
            return {
                "reply": "⚠️ 暂无可用模型，请稍后再试。",
                "is_correct": None, "error_type": None, "finished": False,
                "reasoning": "", "decision": None,
            }

        prompt = (
            f"{self._USER_SEP}"
            f"题目：{clean_question}\n\n"
            f"学生回答：{clean_answer}"
            f"{self._USER_END}"
        )
        raw, reasoning = self._complete(
            decision, prompt, system=self.JUDGE_SYSTEM, temperature=0.2,
        )
        parsed = _extract_json(raw)

        ai_verdict: bool | None = None
        if parsed is not None:
            correct_answer = str(parsed.get("correct_answer") or "")
            error_type = parsed.get("error_type") or None
            feedback = str(parsed.get("feedback") or "").strip()
            if isinstance(parsed.get("is_correct"), bool):
                ai_verdict = parsed["is_correct"]
        else:
            correct_answer = ""
            error_type = None
            feedback = raw

        # ── Step 3: 最终裁决 ──
        # 优先级：SymPy 精确判定 > AI 结构化判定 > AI 回复文本关键词兜底。
        sym = _sympy_equiv(correct_answer, student_final or clean_answer)
        if sym is not None:
            is_correct = bool(sym)
            error_type = None if is_correct else "计算错误"
            if is_correct:
                feedback = ("✅ 回答正确！（已用 SymPy 精确核对）\n\n"
                            f"{feedback or correct_answer}")
        elif ai_verdict is not None:
            is_correct = ai_verdict
            if is_correct:
                error_type = None
                feedback = "✅ 回答正确！\n\n" + (feedback or "")
        else:
            # AI 未给出结构化判定 → 从 AI 的回复文本里找结论关键词
            is_correct, kw_error = self._heuristic_verdict(raw)
            error_type = error_type or kw_error
            feedback = ("✅ 回答正确！\n\n" if is_correct else "") + (feedback or "")

        # ── Step 4: 格式化回复 ──
        if not is_correct:
            if error_type and error_type not in ERROR_TYPES:
                error_type = None
            if error_type:
                feedback += f"\n\n📊 错误类型：{error_type}"
            if correct_answer:
                feedback += f"\n\n参考答案：{correct_answer}"
            feedback += "\n\n💡 可继续追问解题思路，或让我给下一步提示。"

        return {
            "reply": feedback,
            "is_correct": is_correct,
            "error_type": error_type,
            "finished": bool(is_correct),
            "reasoning": reasoning,
            "decision": decision,
        }

    def _extract_final_answer(self, text: str) -> str:
        """从学生回答中提取最终答案。

        常见格式：
        - "答案是 5" → "5"
        - "x=3" → "3"
        - "故选A" → "A"
        - "5" → "5"
        """
        text = text.strip()
        # 提取 "答案是 X" / "X = ..." / "X=" 模式
        m = re.search(r'答案?[是：:]?\s*(.+)$', text, re.MULTILINE)
        if m:
            return m.group(1).strip()
        # 提取 "故选X" / "选X"
        m = re.search(r'选[故]?\s*([A-D])', text)
        if m:
            return m.group(1)
        return text

    def free_chat(self, difficulty: int, message: str, *,
                  task_type: str = "chat") -> dict[str, Any]:
        """自由问答。对话场景才做注入拦截（判题场景不拦，见 _truncate 说明）。

        Args:
            task_type: 任务类型，影响路由槽位。默认 "chat" 走 strong 槽；
                       传 "enrich" 等可走 fast 槽以节省成本。
        """
        if self._looks_like_injection(message):
            return {"reply": "我只回答数学学习相关的问题，换个数学问题试试！",
                    "reasoning": "", "finished": False, "decision": None}
        clean_message = self._truncate(message)
        decision = self.decide(difficulty, clean_message, task_type=task_type)
        if not decision.usable:
            return {"reply": f"⚠️ {decision.reason}", "reasoning": "", "finished": False, "decision": decision}
        text, reasoning = self._complete(
            decision, clean_message, system=self.CHAT_SYSTEM, temperature=0.3,
        )
        return {"reply": text, "reasoning": reasoning, "finished": False, "decision": decision}

    # ---------- 执行：带缓存 + 并发控制 + 监控 + API 溢出 ----------

    def _complete(
        self, decision: RouteDecision, prompt: str, *, system: str, temperature: float,
        use_cache: bool = True, timeout: int | None = None,
    ) -> tuple[str, str]:
        """执行一次补全，返回（正文, 思维链）。带缓存、并发控制、负载监控。

        API 调用失败时，若存在可用本地模型则自动降级回本地。
        use_cache=False 用于要求多样性的场景（如出题）。"""
        if not decision.usable:
            raise RuntimeError(decision.reason)

        # 1. 查缓存
        if use_cache:
            cached = self._cache.get(prompt, system, temperature, decision.model)
            if cached is not None:
                _logger.debug("缓存命中: %s", decision.model)
                return cached

        try:
            return self._execute_complete(decision, prompt, system, temperature, use_cache, timeout)
        except Exception as exc:
            if decision.provider == "api" and decision.fallback_context:
                _logger.warning("API 调用失败，尝试降级本地：%s", exc)
                local = self._decide_local(**decision.fallback_context)
                if local.usable:
                    return self._execute_complete(local, prompt, system, temperature, use_cache, timeout)
            raise

    def _execute_complete(
        self, decision: RouteDecision, prompt: str, system: str, temperature: float,
        use_cache: bool, timeout: int | None,
    ) -> tuple[str, str]:
        """实际执行补全（不处理 API 降级）。"""
        self._guard.acquire(decision.model)
        try:
            start = time.monotonic()
            try:
                if decision.provider == "ollama":
                    result = self._complete_ollama(
                        decision.model, prompt, system, temperature, timeout=timeout)
                elif decision.provider == "api":
                    result = self._complete_api(
                        decision.model, prompt, system, temperature, timeout=timeout)
                else:
                    raise RuntimeError(decision.reason or "无可用模型")

                # 缓存结果
                if use_cache:
                    self._cache.put(prompt, system, temperature, decision.model, result)

                duration = time.monotonic() - start
                self._monitor.record(duration, decision.model, decision.provider, True)
                return result
            except Exception:
                duration = time.monotonic() - start
                self._monitor.record(duration, decision.model, decision.provider, False)
                raise
        finally:
            self._guard.release(decision.model)

    def _complete_ollama(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> tuple[str, str]:
        resolved_model = self._resolve_local_model(model) or model
        client = self._client(resolved_model, timeout=timeout)
        raw = client.chat(prompt, system=system, temperature=temperature)
        reasoning, clean = _split_think(raw)
        return clean, reasoning

    def _complete_ollama_stream(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> Iterator[str]:
        resolved_model = self._resolve_local_model(model) or model
        client = self._client(resolved_model, timeout=timeout)
        yield from client.chat_stream(prompt, system=system, temperature=temperature)

    def _complete_api(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> tuple[str, str]:
        """调用外部 OpenAI 兼容 API（非流式），返回（正文, 思维链）。"""
        api_key = self.api_key
        if not api_key:
            raise RuntimeError("未配置 API Key")
        base_url = self.api_base_url.rstrip("/")
        if not base_url:
            raise RuntimeError("未配置 API base URL")

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }

        try:
            resp = httpx.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                timeout=timeout or getattr(self.config, "api_timeout", 120),
                trust_env=False,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"API 返回错误 {exc.response.status_code}：{exc.response.text}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("API 请求超时") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"API 请求失败：{exc}") from exc

        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or ""
        usage = data.get("usage") or {}
        self._record_api_cost(usage)
        return content, reasoning

    def _complete_api_stream(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> Iterator[str]:
        """调用外部 OpenAI 兼容 API（流式），产出 token 文本。"""
        api_key = self.api_key
        if not api_key:
            raise RuntimeError("未配置 API Key")
        base_url = self.api_base_url.rstrip("/")
        if not base_url:
            raise RuntimeError("未配置 API base URL")

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }

        usage: dict[str, Any] | None = None
        try:
            with httpx.stream(
                "POST",
                f"{base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                timeout=timeout or getattr(self.config, "api_timeout", 120),
                trust_env=False,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    if line.startswith("data: "):
                        line = line[6:]
                    if line.strip() == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    # 最后一条可能只含 usage
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                    token = delta.get("content") or ""
                    if token:
                        yield token
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"API 返回错误 {exc.response.status_code}：{exc.response.text}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("API 请求超时") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"API 请求失败：{exc}") from exc
        finally:
            if usage:
                self._record_api_cost(usage)

    def chat_stream(
        self, decision: RouteDecision, prompt: str, *, system: str, temperature: float,
        timeout: int | None = None,
    ) -> Iterator[str]:
        """统一流式入口。API 失败时自动降级到本地 Ollama 流式。"""
        if not decision.usable:
            raise RuntimeError(decision.reason)

        model = decision.model
        self._guard.acquire(model)
        start = time.monotonic()
        try:
            if decision.provider == "api":
                try:
                    yield from self._complete_api_stream(
                        model, prompt, system, temperature, timeout=timeout)
                    self._monitor.record(time.monotonic() - start, model, "api", True)
                    return
                except Exception as exc:
                    self._monitor.record(time.monotonic() - start, model, "api", False)
                    _logger.warning("API 流式失败，降级本地：%s", exc)
                    self._guard.release(model)
                    local = self._decide_local(**(decision.fallback_context or {}))
                    if not local.usable:
                        raise RuntimeError("API 与本地均不可用") from exc
                    model = local.model
                    self._guard.acquire(model)
                    start = time.monotonic()
                    yield from self._complete_ollama_stream(
                        model, prompt, system, temperature, timeout=timeout)
                    self._monitor.record(time.monotonic() - start, model, "ollama", True)
                    return
            yield from self._complete_ollama_stream(
                model, prompt, system, temperature, timeout=timeout)
            self._monitor.record(time.monotonic() - start, model, "ollama", True)
        finally:
            self._guard.release(model)

    def complete_vision(self, image_b64: str, prompt: str, *,
                        system: str = "", mime: str = "image/jpeg",
                        temperature: float = 0.1, timeout: int | None = None) -> str:
        """视觉模型补全：传入 base64 图片 + 指令，返回文本。

        走 vision 槽（可独立配置供应商/Key/模型，默认跟随主 API）。
        OpenAI 兼容 content-parts 格式，智谱/百炼/DeepSeek 均适用。
        """
        if not self.vision_ready:
            raise RuntimeError("视觉模型未配置：请在设置页配置视觉供应商/模型（智谱 GLM-4V-Flash 免费）")
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({
            "role": "user",
            "content": [
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
                {"type": "text", "text": prompt},
            ],
        })
        payload = {
            "model": self.vision_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        try:
            resp = httpx.post(
                f"{self.vision_base_url.rstrip('/')}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.vision_api_key}",
                         "Content-Type": "application/json"},
                timeout=timeout or getattr(self.config, "api_timeout", 120),
                trust_env=False,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"视觉 API 返回错误 {exc.response.status_code}：{exc.response.text[:200]}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("视觉 API 请求超时") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"视觉 API 请求失败：{exc}") from exc
        usage = data.get("usage") or {}
        if usage:
            self._record_api_cost(usage)
        choice = (data.get("choices") or [{}])[0]
        return (choice.get("message") or {}).get("content") or ""

    # ---------- API 成本追踪 ----------

    def _api_cost_file(self) -> Path:
        data_dir = Path(getattr(self.config, "data_dir", Path.home() / ".apex"))
        return data_dir / "api_usage.json"

    def _load_api_cost(self) -> dict[str, Any]:
        if self._cost_data is not None:
            return self._cost_data
        path = self._api_cost_file()
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                loaded = {}
            # 旧格式兼容：v5.6 及更早的 api_usage.json 是日期 key 扁平结构
            # 形如 {"2026-07-03": 0.026, ...}，新代码期望月度聚合结构。
            if loaded and "month" not in loaded:
                # 检测是否全是日期 key（旧格式）
                is_legacy = all(
                    isinstance(v, (int, float))
                    for k, v in loaded.items()
                    if k and k[0].isdigit()
                )
                if is_legacy:
                    # 重置为新格式空结构（旧数据精度损失可接受）
                    loaded = {}
                    self._save_api_cost(loaded)
            self._cost_data = loaded
        else:
            self._cost_data = {}
        return self._cost_data

    def _save_api_cost(self, data: dict[str, Any]) -> None:
        path = self._api_cost_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self._cost_data = data

    def _record_api_cost(self, usage: dict[str, Any]) -> None:
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = prompt_tokens + completion_tokens
        rate_in, rate_out = self._API_PRICES_PER_M.get(
            self.api_provider, self._API_PRICES_PER_M["custom"])
        cost = prompt_tokens / 1e6 * rate_in + completion_tokens / 1e6 * rate_out

        month = datetime.now().strftime("%Y-%m")
        with self._cost_lock:
            data = self._load_api_cost()
            if data.get("month") != month:
                data = {
                    "month": month,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cost_cny": 0.0,
                    "calls": 0,
                }
            data["prompt_tokens"] = data.get("prompt_tokens", 0) + prompt_tokens
            data["completion_tokens"] = data.get("completion_tokens", 0) + completion_tokens
            data["total_tokens"] = data.get("total_tokens", 0) + total_tokens
            data["cost_cny"] = data.get("cost_cny", 0.0) + cost
            data["calls"] = data.get("calls", 0) + 1
            self._save_api_cost(data)

    def api_cost_report(self) -> dict[str, Any]:
        """返回当月 API 调用成本报告。"""
        with self._cost_lock:
            data = self._load_api_cost()
            month = datetime.now().strftime("%Y-%m")
            if data.get("month") != month:
                return {
                    "month": month,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cost_cny": 0.0,
                    "calls": 0,
                    "budget_cny": getattr(self.config, "api_monthly_budget", 200.0),
                }
            return {
                **data,
                "budget_cny": getattr(self.config, "api_monthly_budget", 200.0),
            }

    # ---------- 辅助 ----------

    @staticmethod
    def _heuristic_verdict(text: str) -> tuple[bool, str | None]:
        """JSON 失败时的兜底判定。"""
        t = text or ""
        positive = any(k in t for k in ("回答正确", "完全正确", "答案正确", "判定：正确", "结论：正确"))
        negative = any(k in t for k in ("回答错误", "答案错误", "不正确", "判定：错误", "结论：错误"))
        is_correct = positive and not negative
        error_type = None
        if not is_correct:
            for cls in ERROR_TYPES:
                if cls in t:
                    error_type = cls
                    break
        return is_correct, error_type

    def _ollama_alive(self) -> bool:
        now = time.monotonic()
        if self._alive_cache and now - self._alive_cache[0] < _ALIVE_TTL:
            return self._alive_cache[1]
        try:
            base_client = OllamaClient(
                base_url=getattr(self.config, "ollama_base_url", "http://localhost:11434"),
                timeout=10,
            )
            alive = base_client.is_available()
        except Exception:
            alive = False
        self._alive_cache = (now, alive)
        if not alive:
            self._models_cache = None
        return alive

    def _installed_models(self) -> list[str]:
        now = time.monotonic()
        if self._models_cache and now - self._models_cache[0] < _MODELS_TTL:
            return self._models_cache[1]
        try:
            base_client = OllamaClient(
                base_url=getattr(self.config, "ollama_base_url", "http://localhost:11434"),
                timeout=10,
            )
            models = base_client.list_models()
        except Exception:
            models = []
        self._models_cache = (now, models)
        return models

    def _resolve_local_model(self, model: str) -> str | None:
        """解析本地模型名。支持精确匹配和常见 tag 模糊匹配（例如 deepseek-r1:7b 匹配 deepseek-r1:8b/latest）。"""
        installed = self._installed_models()
        if not installed:
            return None
        
        # 1. 精确匹配
        if model in installed:
            return model
            
        # 2. 如果 model 含有 tag，比如 "name:tag"
        if ":" in model:
            base, tag = model.split(":", 1)
            # 尝试匹配同前缀的其他 tag（如 8b, latest 等）
            for m in installed:
                if ":" in m:
                    m_base, m_tag = m.split(":", 1)
                    if m_base == base:
                        return m
                elif m == base:
                    return m
        else:
            # 没有 tag，找有没有带 tag 的已安装版本
            for m in installed:
                if m == model or m.startswith(model + ":"):
                    return m
        return None

    def _has_model(self, model: str) -> bool:
        return self._resolve_local_model(model) is not None

    def _client(self, model: str, timeout: int | None = None) -> OllamaClient:
        resolved = self._resolve_local_model(model) or model
        effective_timeout = timeout or getattr(self.config, "ollama_timeout", 120)
        key = (resolved, effective_timeout)
        if key not in self._clients:
            self._clients[key] = OllamaClient(
                model=resolved,
                base_url=getattr(self.config, "ollama_base_url", "http://localhost:11434"),
                timeout=effective_timeout,
            )
        return self._clients[key]

    # ---------- v5.2 新增：健康报告增强 ----------

    def health_report(self) -> dict[str, Any]:
        """供 settings API 返回前端的可用性报告（含缓存和负载信息）。"""
        alive = self._ollama_alive()
        models = self._installed_models() if alive else []
        workhorse = self.workhorse_model

        strong_decision = self.decide(3, task_type="general")
        fast_decision = self.decide(3, task_type="enrich")
        prefer_local = bool(getattr(self.config, "prefer_local_model", False))
        if strong_decision.provider == "api":
            engine = f"外部 API（{self.api_provider}）"
        elif strong_decision.provider == "ollama":
            engine = "本地 Ollama" + ("（本地优先模式）" if prefer_local else "（API 未配置，兜底中）")
        else:
            engine = "不可用"

        return {
            "engine": engine,
            "prefer_local": prefer_local,
            "ollama_available": alive,
            "ollama_models": models,
            "workhorse_model": workhorse,
            "workhorse_ready": self._has_model(workhorse),
            "routing": {
                "批改/判题/对话（strong）": strong_decision.model or strong_decision.reason,
                "富化/导入（fast）": fast_decision.model or fast_decision.reason,
                "视觉（拍照/OCR）": self.vision_model if self.vision_ready else "未配置",
            },
            "cache": self._cache.stats,
            "load": {
                "overall": self._monitor.get_latency(),
                "ollama": self._monitor.get_latency(provider="ollama"),
                "api": self._monitor.get_latency(provider="api"),
            },
            "api": {
                "enabled": self.api_enabled,
                "ready": self.api_ready,
                "provider": self.api_provider,
                "base_url": self.api_base_url,
                "model": self.api_model,
                "model_fast": self.api_model_for("fast"),
                "vision_ready": self.vision_ready,
                "vision_model": self.vision_model,
                "key_set": bool(self.api_key),
                "budget_exceeded": self._budget_exceeded(),
                "queue_depth": self._guard.queue_depth,
                "cost": self.api_cost_report(),
            },
        }

    def warmup(self) -> bool:
        """后台预热日常主力模型。"""
        if not self._ollama_alive():
            return False
        try:
            return self._client(self.workhorse_model).warmup()
        except Exception:
            return False


# ── 全局单例 ──────────────────────────────────────────────────────
_instance: AIRouter | None = None


def get_airouter() -> AIRouter:
    """获取 AIRouter 全局单例（懒加载，配置变更时自动生效）。"""
    global _instance
    if _instance is None:
        _instance = AIRouter()
    return _instance


def reset_airouter() -> None:
    """重置单例（配置变更后调用，让下次请求重新加载新配置）。"""
    global _instance
    _instance = None
