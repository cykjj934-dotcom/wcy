"""AI 训练舱路由引擎 -- CPU Ollama + API 混合架构,SymPy 给数学最终裁决。

设计原则(v8.0 CPU + API 混合架构)::

  数学"对不对"          → SymPy(apex-math)      永远裁决:精确、瞬时、0 成本

  【前期】CPU 服务器 + API 混合:
    不急/质量不敏感      → 本地 Ollama(CPU)      省 API 钱:出题/富化/话术
    必须高质量           → 云端 API 瀑布链        判题/证明/压轴 → GLM/DeepSeek/Gemini
    本地不可用           → 自动降级到 API 兜底
    API 不可用            → 自动降级到本地兜底

  【后期】GPU 上量:
    用户多了上 GPU 跑大模型(详见 AI_GPU_SCALE_PLAN.md),
    API 逐步从主力降为压轴/证明专用。

v5.2 增强:
  * 响应缓存:相同 prompt → 命中缓存直接返回,节省 Token + 降低延迟
  * 并发控制:按模型/供应商限流,排队等待而非同时打爆
  * 负载监控:记录每次请求的耗时、Token 用量、失败率,暴露 /api/cockpit/health
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import threading
from collections import deque, OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

import os

import httpx

from apex_logger import get_logger

# Socratic 防漏答案:引导模式下检测 LLM 违规直给答案(触发一次重试)。
# 步骤校验统一走 core/step_checker.py(apex-math 引擎)--不再维护第二套。
try:
    from apex_web.core.socratic_prompts import enforce_socratic
    _HAS_SOCRATIC = True
except ImportError:
    _HAS_SOCRATIC = False

_logger = get_logger(__name__)

# 难度 → 文案
DIFFICULTY_LEVELS = {
    1: "简单基础题",
    2: "较易常规题",
    3: "中等高考题",
    4: "较难压轴题",
    5: "困难竞赛题",
}

# 6 类高考错因(与 apex 全局对齐)
ERROR_TYPES = ("概念错误", "公式错误", "计算错误", "审题错误", "步骤缺失", "方法错误")

# 可用性探测缓存有效期(秒)
_ALIVE_TTL = 15.0
_MODELS_TTL = 30.0

# ── 缓存配置 ──────────────────────────────────────────────────────
_CACHE_MAX_SIZE = 256          # 最多缓存 256 条
_CACHE_TTL = 300               # 缓存 5 分钟过期
_CONCURRENT_LIMIT = 4          # 每个本地模型最多 4 个并发
_API_CONCURRENT_LIMIT = 3      # 外部 API 全局并发默认上限(免费档友好;可被 config.api_concurrency 覆盖)
_API_GUARD_PREFIX = "api:"     # 以此前缀命名的闸口共享 API 并发额度(含对话槽与视觉槽)
_API_COOLDOWN_SECS = 60        # 撞 429 后 API 熔断冷却秒数(期间直接走本地,不再打 API)
_OLLAMA_PROBE_TTL = 60.0       # 本地 Ollama 在线探测的缓存秒数（避免每请求一次 HTTP）
_MAX_INLINE_RETRY_AFTER = 5    # 供应商 retry-after 超过这个秒数就不原地等,直接换下一档
_MAX_TIMEOUT_RETRIES = 1       # 超时最多就地重试几次;再多不如换下一档(单次超时 120s)
_LOAD_WINDOW = 60              # 负载监控滑动窗口(秒)
_LOAD_SAMPLES = 50             # 监控采样数


_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


class AIUpstreamError(RuntimeError):
    """全部供应商档位失败后的统一出口。message 面向学生可读。

    API 层只需 except RuntimeError 即可覆盖(本类继承之)--此前 429/401
    等 HTTPStatusError 裸抛穿透端点,学生看到的是 500"服务器内部错误"。
    """


# 共享连接池:此前每次调用裸 httpx.post,对供应商域名每请求做一次全新
# TLS 握手(+100~300ms)。多用户 SaaS 下必须复用连接。httpx.Client 线程安全。
_HTTP = httpx.Client(
    trust_env=False,
    limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
)


@dataclass
class RouteDecision:
    """路由决策结果。provider ∈ {ollama, api, none}。

    degraded:本次请求实际执行方与决策不一致(API 运行时失败降级到了本地)。
    执行层降级后会**就地改写** provider/model 并置位,让调用方拿到的是
    "实际服务者"而非"计划服务者"--前端据此提示学生"本次由本地模型完成",
    避免质量突降时学生一头雾水(审计 #28)。
    """

    provider: str
    model: str
    reason: str
    fallback_context: dict[str, Any] | None = None
    degraded: bool = False

    @property
    def usable(self) -> bool:
        return self.provider in ("ollama", "api")


# ── 响应缓存 ──────────────────────────────────────────────────────
class ResponseCache:
    """LRU 缓存:key → (timestamp, result),基于 OrderedDict。线程安全。"""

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
            # LRU: 命中时移动到末尾(最近使用)
            self._store.move_to_end(k)
            # 更新时间戳
            self._store[k] = (now, val)
            self._hits += 1
            return val

    def put(self, prompt: str, system: str, temperature: float, model: str, value: Any) -> None:
        k = self._key(prompt, system, temperature, model)
        with self._lock:
            # LRU 逐出:超限时删除最久未使用的(第一个)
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
    """限制并发请求数并暴露排队深度。

    两类闸口:
      * 本地模型--按模型名各占一个,上限 ``limit``(默认 4);
      * 外部 API--闸口名以 ``api:`` 前缀命名(如 ``api:zhipu``),共享
        ``api_limit`` 额度(默认 3,免费档友好)。对话槽与视觉槽若同供应商
        即共用同一闸口,从而把该账号的**总**并发压在免费限额内,宁可排队
        也不同时打爆触发 429。
    """

    def __init__(self, limit: int = _CONCURRENT_LIMIT,
                 api_limit: int = _API_CONCURRENT_LIMIT) -> None:
        self._limit = limit
        self._api_limit = max(1, api_limit)
        self._semaphores: dict[str, threading.Semaphore] = {}
        self._pending: dict[str, int] = {}
        self._acquired: dict[str, int] = {}
        self._lock = threading.Lock()

    def _get_sem(self, model: str) -> threading.Semaphore:
        with self._lock:
            if model not in self._semaphores:
                limit = self._api_limit if model.startswith(_API_GUARD_PREFIX) else self._limit
                self._semaphores[model] = threading.Semaphore(limit)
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
            # 信号量已满,忽略重复释放
            pass
        with self._lock:
            self._acquired[model] = max(0, self._acquired.get(model, 0) - 1)

    @property
    def queue_depth(self) -> int:
        """当前正在等待(未获得信号量)的请求总数。"""
        with self._lock:
            return sum(self._pending.values())


# ── 负载监控 ──────────────────────────────────────────────────────
@dataclass
class LoadSample:
    timestamp: float
    duration: float
    model: str
    provider: str  # 恒为 "ollama"(保留字段以兼容历史监控数据结构)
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
    """把 deepseek-r1 输出里的 <think>...</think> 拆成(思维链, 干净正文)。"""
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
    """是否是可交给 SymPy 判等的"干净最终答案"(纯表达式/数值,无集合、无中文散文)。"""
    s = (text or "").strip()
    if not s or len(s) > 80:
        return False
    if "{" in s or "}" in s or _CJK_RE.search(s):
        return False
    return bool(_ALG_RE.search(s))


def _sympy_equiv(correct: str, student: str) -> bool | None:
    """用 SymPy 判定两个最终答案是否等价。无法判定(非表达式/解析失败)时返回 None。"""
    if not _judgeable(correct) or not _judgeable(student):
        return None
    try:
        from apex_math import are_equivalent, parse_expression
        return bool(are_equivalent(parse_expression(student), parse_expression(correct)))
    except Exception:  # noqa: BLE001
        return None


class AIRouter:
    """AI 模型智能路由器(v8.0:CPU Ollama + 云端 API 混合架构)。

    两阶段架构:

    【前期·CPU 混合】:不急的任务走本地 Ollama 省钱,必须高质量的任务走 API。
      - 本地 Ollama 优先:出题(generate)/ 富化(enrich)/ 文档导入(doc) → 省 API 费
      - 云端 API 优先:判题(judge)/ 证明(proof)/ 压轴题 → 质量第一
      - 双路径互为兜底:Ollama 挂了走 API,API 挂了走 Ollama

    【后期·GPU 上量】:用户增长后,本地 GPU 跑大模型替代大部分 API。
      详见 AI_GPU_SCALE_PLAN.md。

    云端 API 瀑布链(任一供应商 Key 未配置则跳过该档):
      * 主力       智谱 GLM-4.5-Flash(永久免费,零成本)
      * 兜底       DeepSeek-V4-Flash(主力 429/失败时的低价备选)
      * 压轴增强   DeepSeek-V4-Pro(难度≥4 或高价值任务)
      * 证明兜底   Gemini-2.5-Pro(多步证明/数学推理)

    基础设施:ResponseCache / ConcurrencyGuard / LoadMonitor / 成本追踪。
    """

    # 供应商 OpenAI 兼容端点(一套 httpx 客户端通吃)。
    # gemini 走 Google 的 OpenAI 兼容网关。custom 无预设,base_url 必须显式配。
    # 注册表口径唯一（v8.3）：本表、_API_PRESET_MODELS、settings._PROVIDER_META
    # 三处的供应商集合必须一致，有测试锁住。kimi 已移除（k2 ¥4/¥16 输出重口径下
    # 太贵）；dashscope/siliconflow 幽灵表项已删。
    #
    # Agnes AI（2026-07 新增）：免费主力。免费额度 1000次/天/Key，断点续传 100并发，
    # 支持视觉。Base URL: https://apihub.agnes-ai.com/v1（OpenAI 兼容）。
    # 模型：GET /v1/models 实测真实清单为 agnes-1.5-flash / agnes-2.0-flash /
    # agnes-video-v2.0 / agnes-image-2.0-flash / agnes-image-2.1-flash——
    # 没有 2.5/2.6 系列（此前是臆造的型号名，未经验证就写进预设，属于典型
    # "样子货"配置：界面看着能选，一发真实请求就 404。已用 GET /models 实测
    # 校正。agnes-2.0-flash 经真实调用验证可对话（46s/次，延迟不稳定，
    # 9.7~46s 区间浮动，判断是免费层排队）且接受 image_url 多模态输入。
    _API_DEFAULT_BASE_URLS = {
        "zhipu": "https://open.bigmodel.cn/api/paas/v4",
        "agnes": "https://apihub.agnes-ai.com/v1",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "doubao": "https://ark.cn-beijing.volces.com/api/v3",
        "deepseek": "https://api.deepseek.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    }
    # 各供应商三槽默认模型（2026-07 实价调研后重定，见 _API_PRICES 注释）。
    #
    # 选型依据：本应用实测**输出 token 是输入的约 2 倍**（判题/批改/出题都是
    # 长输出），所以真实成本 ≈ 0.34×输入价 + 0.66×输出价，输出价才是主导项。
    #
    #   agnes    agnes-2.0-flash（实测存在，真实模型名，非估计），免费，
    #            文本+视觉同模型双可用。实测延迟 9.7~46s 不稳定（免费层排队），
    #            交互式判题/对话会感觉慢，但异步批量任务（补答案/标注/出题）
    #            不受影响——本应用这些任务本就跑后台线程，用户不等待。
    #   zhipu    glm-4.7-flash 永久免费（AIME 91.6），1 并发，后备免费档。
    #   deepseek v4-flash ¥1/¥2（高峰翻倍），输出价低但无视觉。
    _API_PRESET_MODELS: dict[str, dict[str, str]] = {
        "agnes": {"strong": "agnes-2.0-flash", "fast": "agnes-2.0-flash",
                  "vision": "agnes-2.0-flash"},
        "zhipu": {"strong": "glm-4.7-flash", "fast": "glm-4.7-flash", "vision": "glm-4.6v-flash"},
        "qwen": {"strong": "qwen3.5-flash", "fast": "qwen3.5-flash", "vision": "qwen3-vl-flash"},
        "doubao": {"strong": "doubao-seed-2-0-mini-260215", "fast": "doubao-seed-2-0-mini-260215",
                   "vision": "doubao-seed-2-0-lite-260215"},
        "deepseek": {"strong": "deepseek-v4-flash", "fast": "deepseek-v4-flash", "vision": ""},
        "gemini": {"strong": "gemini-2.5-pro", "fast": "gemini-2.5-flash", "vision": "gemini-2.5-flash"},
    }
    # 跨供应商兜底池（按本应用口径由便宜到贵排序，仅取有 Key 的档）。
    #
    # 这里必须是**一个池子而不是单一供应商**：主力撞 429 熔断时，同厂备用
    # 模型与主力共享同一账号的限流，换供应商才是真逃生。写死成一家的话，
    # 用户恰好没配那家 Key 就等于没有逃生路径——链会退回同厂模型继续挨限流。
    _CHAIN_CHEAP: tuple[tuple[str, str], ...] = (
        ("zhipu", "glm-4.7-flash"),                   # 免费，仅 1 并发
        ("qwen", "qwen3.5-flash"),                    # ¥0.2 / ¥2
        ("doubao", "doubao-seed-2-0-mini-260215"),    # ¥0.2 / ¥2
        ("deepseek", "deepseek-v4-flash"),            # ¥1 / ¥2（高峰 ×2）
    )
    _CHAIN_PRO = ("deepseek", "deepseek-v4-flash")     # 压轴（¥1/¥2，不用 pro）
    _CHAIN_PROOF = ("gemini", "gemini-2.5-pro")        # 证明

    def _cheap_chain(self, exclude_provider: str = "") -> list[tuple[str, str]]:
        """可用的跨供应商兜底档（已按价格排序，排除主力所属供应商）。"""
        return [(p, m) for p, m in self._CHAIN_CHEAP
                if p != exclude_provider and self._provider_ready(p)]
    # 同供应商备用模型:主力被限流时的第一退路,**不需要任何额外 Key**。
    # 跨供应商那几档要求用户另外配 DeepSeek/Gemini 的 Key,只配了一家的用户
    # 会被 _provider_ready 全部过滤掉--链塌缩成单点,主力一 429 就彻底无路,
    # 表现为"明明配好了 API 却什么都生成不了"。免费档的常态恰恰是「某个模型
    # 被限流」而非「整个账号不可用」,换个同厂模型即可续命。
    # 每家至少要有一个**与主力不同**的模型，否则只配一家 Key 的用户链会
    # 塌缩成单点（alts 被"排除主力自身"过滤成空），主力一 429 就彻底无路。
    # DeepSeek 全线只有 flash/pro 两款：pro 虽贵，但"贵着能用"永远优于"挂掉"，
    # 只在主力失败后才轮到它。有测试逐供应商锁死不塌缩。
    _PROVIDER_FALLBACK_MODELS: dict[str, tuple[str, ...]] = {
        "zhipu": ("glm-4-flash", "glm-z1-flash"),
        "qwen": ("qwen-flash", "qwen-turbo"),
        "doubao": ("doubao-seed-2-0-lite-260215", "doubao-seed-2-0-pro-260215"),
        "deepseek": ("deepseek-v4-flash", "deepseek-v4-pro"),
        "gemini": ("gemini-2.5-flash", "gemini-2.5-pro"),
        "agnes": ("agnes-1.5-flash",),
    }
    # 成本:元 / 百万 token(输入, 输出),按「供应商+模型」精确计价。
    # 此前按主供应商一口价:瀑布链降级到 DeepSeek/Gemini 的调用会按主力
    # zhipu 的 ¥0 入账,预算护栏 _budget_exceeded 对付费档永不生效。
    # 2026-07 官方价目实调（元/百万 token，输入/输出，非高峰）。DeepSeek 已
    # 实行峰谷定价：每日 9:00-12:00 与 14:00-18:00（北京时间）单价翻倍，
    # 由 _peak_multiplier 动态乘算——静态表按平时价填。
    _API_PRICES: dict[tuple[str, str], tuple[float, float]] = {
        # Agnes AI（免费，1000次/天，视觉同模型）
        ("agnes", "agnes-2.0-flash"): (0.0, 0.0),
        ("agnes", "agnes-1.5-flash"): (0.0, 0.0),   # 同厂回退，同为免费层
        # 智谱免费档（永久免费，含免费视觉）
        ("zhipu", "glm-4.7-flash"): (0.0, 0.0),
        ("zhipu", "glm-4-flash"): (0.0, 0.0),
        ("zhipu", "glm-z1-flash"): (0.0, 0.0),
        ("zhipu", "glm-4v-flash"): (0.0, 0.0),
        ("zhipu", "glm-4.6v-flash"): (0.0, 0.0),
        ("zhipu", "glm-4.6v"): (1.0, 3.0),
        ("zhipu", "glm-4.7-flashx"): (0.5, 2.9),   # 付费同模型，有并发
        # 通义千问（阿里云百炼）
        ("qwen", "qwen3.5-flash"): (0.2, 2.0),
        ("qwen", "qwen-flash"): (0.2, 2.0),
        ("qwen", "qwen-turbo"): (0.3, 0.6),
        ("qwen", "qwen3.5-plus"): (2.0, 8.0),
        ("qwen", "qwen3-vl-flash"): (0.2, 2.0),
        # 豆包（火山方舟，Seed 2.0 系列 ≤32k 档）
        ("doubao", "doubao-seed-2-0-mini-260215"): (0.2, 2.0),
        ("doubao", "doubao-seed-2-0-lite-260215"): (0.6, 3.6),
        ("doubao", "doubao-seed-2-0-pro-260215"): (3.2, 16.0),
        # DeepSeek（平时价；高峰 ×2）
        ("deepseek", "deepseek-v4-flash"): (1.0, 2.0),
        ("deepseek", "deepseek-v4-pro"): (3.0, 12.0),
        # Gemini
        ("gemini", "gemini-2.5-flash"): (2.2, 8.8),
        ("gemini", "gemini-2.5-pro"): (8.0, 24.0),
    }
    # 峰谷定价：仅 DeepSeek 实行。北京时间 9-12 点、14-18 点单价翻倍。
    # 批量任务（AI 补答案 / 配图重生成 / 富化）排到夜间可直接省一半。
    _PEAK_PROVIDERS = frozenset({"deepseek"})
    _PEAK_HOURS = ((9, 12), (14, 18))
    _PEAK_MULTIPLIER = 2.0
    # 供应商级兜底单价(未知模型时取该供应商的保守高价档)
    _API_PRICES_PER_M: dict[str, tuple[float, float]] = {
        "zhipu": (1.0, 3.0),        # 未知 zhipu 模型按付费视觉档保守估
        "agnes": (0.0, 0.0),        # 目前 Agnes 全系（含 image/video）均为免费层
        "qwen": (2.0, 8.0),
        "doubao": (3.2, 16.0),
        "deepseek": (3.0, 12.0),
        "gemini": (8.0, 24.0),
        "custom": (2.0, 4.0),
    }

    @classmethod
    def _peak_multiplier(cls, provider: str, now: Any = None) -> float:
        """峰谷定价系数。DeepSeek 在北京时间 9-12、14-18 点单价翻倍。

        预算护栏与用量统计都要按**实际计费**算——按平时价记账会在高峰期
        少记一半，护栏形同虚设。
        """
        if provider not in cls._PEAK_PROVIDERS:
            return 1.0
        import datetime
        if now is None:
            now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
        hour = now.hour
        for start, end in cls._PEAK_HOURS:
            if start <= hour < end:
                return cls._PEAK_MULTIPLIER
        return 1.0

    def _price_for(self, provider: str, model: str) -> tuple[float, float]:
        exact = self._API_PRICES.get((provider, (model or "").lower()))
        if exact is None:
            exact = self._API_PRICES_PER_M.get(provider, self._API_PRICES_PER_M["custom"])
        mult = self._peak_multiplier(provider)
        return (exact[0] * mult, exact[1] * mult) if mult != 1.0 else exact
    # ── 智能分槽 ────────────────────────────────────────────────────
    _ALWAYS_FAST_TASKS = frozenset({"enrich", "doc"})
    _ALWAYS_STRONG_TASKS = frozenset({"generate", "spec", "problem"})
    _PROOF_TASKS = frozenset({"proof"})   # 多步证明 → 证明兜底档优先
    _HARD_DIFFICULTY_THRESHOLD = 4

    PROBLEM_SYSTEM = (
        "你是高考数学命题专家。只输出一道题目本身,不要给出答案或解题过程。"
        "数学公式一律用 LaTeX(行内 $...$)。"
    )
    JUDGE_SYSTEM = (
        "你是高考数学阅卷老师。学生在回答一道题。请你先独立解出该题的最终答案,"
        "再判断学生答案是否正确,并按高考标准指出错误类型。"
        "只输出一个 JSON 对象,不要任何额外文字,格式:"
        '{"correct_answer": "标准最终答案(尽量是纯表达式/数值,便于核对)", '
        '"is_correct": true/false, '
        '"error_type": "概念错误|公式错误|计算错误|审题错误|步骤缺失|方法错误 之一,正确则为 null", '
        '"feedback": "给学生的分步点评,公式用 LaTeX"}'
    )
    CHAT_SYSTEM = "你是高考数学名师,循循善诱。数学公式用 LaTeX(行内 $...$)。"

    def __init__(self, config: Any | None = None) -> None:
        self._config = config

        # 基础设施组件
        self._cache = ResponseCache()
        api_conc = getattr(config, "api_concurrency", _API_CONCURRENT_LIMIT) if config else _API_CONCURRENT_LIMIT
        self._guard = ConcurrencyGuard(api_limit=api_conc)
        self._monitor = LoadMonitor()

        # API 成本追踪
        self._cost_lock = threading.Lock()
        self._cost_data: dict[str, Any] | None = None

        # 429 熔断:撞到限流后让主供应商冷却一段时间,期间直接跳到瀑布链下一档,
        # 避免每个请求都白白重试再降级(多用户下免费档尤其致命)。
        self._api_cooldown_until = 0.0
        self._ollama_probe_at = 0.0      # 上次探测时刻（0 表示尚未探测）
        self._ollama_probe_ok = False

    # ---------- 配置(始终读活配置) ----------

    @property
    def config(self) -> Any:
        if self._config is not None:
            return self._config
        from apex_config import get_config
        return get_config()

    def _provider_key(self, provider: str) -> str:
        """解析某供应商的 API Key。主供应商用 api_key;其余用专属字段/环境变量。

        云原生:Key 优先来自环境变量(密钥管理注入),config 字段是本地兜底。
        """
        if provider == self.api_provider:
            return self.api_key
        env_map = {
            "deepseek": "APEX_DEEPSEEK_KEY",
            "gemini": "APEX_GEMINI_KEY",
            "zhipu": "APEX_ZHIPU_KEY",
            "qwen": "APEX_QWEN_KEY",
            "doubao": "APEX_DOUBAO_KEY",
            "agnes": "APEX_AGNES_KEY",
        }
        env_val = os.environ.get(env_map.get(provider, ""), "").strip()
        if env_val:
            return env_val
        return (getattr(self.config, f"{provider}_api_key", "") or "").strip()

    def _provider_base_url(self, provider: str) -> str:
        if provider == self.api_provider and (getattr(self.config, "api_base_url", "") or ""):
            return self.api_base_url
        return self._API_DEFAULT_BASE_URLS.get(provider, "")

    def _provider_ready(self, provider: str) -> bool:
        return bool(self._provider_key(provider)) and bool(self._provider_base_url(provider))

    @property
    def api_enabled(self) -> bool:
        return bool(getattr(self.config, "api_enabled", False))

    @property
    def api_provider(self) -> str:
        return getattr(self.config, "api_provider", "zhipu") or "zhipu"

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
        """解析槽位对应的模型名:显式配置 > 供应商预设 > strong 槽回落。"""
        provider = self.api_provider
        preset = self._API_PRESET_MODELS.get(provider, {})
        if slot == "fast":
            return (getattr(self.config, "api_model_fast", "") or ""
                    ) or preset.get("fast", "") or self.api_model_for("strong")
        # strong(默认槽)
        return (getattr(self.config, "api_model", "") or "") or preset.get("strong", "")

    @property
    def api_model(self) -> str:
        return self.api_model_for("strong")

    @property
    def api_ready(self) -> bool:
        return (self.api_enabled and bool(self.api_key)
                and bool(self.api_model) and bool(self.api_base_url))

    # ---- 本地 Ollama(CPU 推理,零成本日常任务)----

    @property
    def ollama_enabled(self) -> bool:
        return bool(getattr(self.config, "ollama_enabled", False))

    @property
    def ollama_base_url(self) -> str:
        return getattr(self.config, "ollama_base_url", "http://localhost:11434") or "http://localhost:11434"

    @property
    def ollama_model(self) -> str:
        return getattr(self.config, "ollama_model", "qwen3:8b") or "qwen3:8b"

    @property
    def ollama_model_fast(self) -> str:
        return getattr(self.config, "ollama_model_fast", "qwen3:4b") or "qwen3:4b"

    @property
    def ollama_ready(self) -> bool:
        """轻量探测 Ollama 是否在线(不拉取模型列表,只 ping API)。

        结果按 :data:`_OLLAMA_PROBE_TTL` 缓存。此前每次访问都真发一次 HTTP，
        而 decide() 每个请求都会读它——本机 Ollama 没跑时还好（连接立即被拒），
        但云服务器的安全组常把无人监听的端口 **DROP 而非 REJECT**，那样每次
        探测都要耗满 3 秒超时，等于给每一次 AI 请求平白加 3 秒。
        """
        if not self.ollama_enabled:
            return False
        now = time.monotonic()
        if self._ollama_probe_at and now - self._ollama_probe_at < _OLLAMA_PROBE_TTL:
            return self._ollama_probe_ok
        try:
            resp = _HTTP.get(f"{self.ollama_base_url}/api/tags", timeout=3.0)
            ok = resp.status_code == 200
        except Exception:  # noqa: BLE001
            ok = False
        self._ollama_probe_ok = ok
        self._ollama_probe_at = now
        return ok

    def _ollama_models(self) -> list[str]:
        """返回已拉取的模型名列表(用于健康面板展示)。"""
        try:
            resp = _HTTP.get(
                f"{self.ollama_base_url}/api/tags",
                timeout=5.0,
            )
            if resp.status_code == 200:
                models = resp.json().get("models", [])
                return [m["name"] for m in models]
        except Exception:
            pass
        return []

    def _complete_ollama(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> tuple[str, str]:
        """调用本地 Ollama OpenAI 兼容端点,返回(正文, 思维链)。"""
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        resp = _HTTP.post(
            f"{self.ollama_base_url}/v1/chat/completions",
            json=payload,
            timeout=timeout or 300,  # CPU 推理慢,放宽到 300s
        )
        resp.raise_for_status()
        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or ""
        return content, reasoning

    def _complete_ollama_stream(
        self, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> Iterator[tuple[str, str]]:
        """流式调用本地 Ollama,产出 ("token"|"reasoning", 文本) 事件元组。"""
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
        with _HTTP.stream(
            "POST",
            f"{self.ollama_base_url}/v1/chat/completions",
            json=payload,
            timeout=timeout or 300,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line or not line.startswith("data: "):
                    continue
                line = line[6:]
                if line.strip() == "[DONE]":
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                reasoning = delta.get("reasoning_content") or ""
                if reasoning:
                    yield ("reasoning", reasoning)
                token = delta.get("content") or ""
                if token:
                    yield ("token", token)

    # ---- 视觉模型(拍照录题 / 扫描件 OCR)----

    @property
    def vision_provider(self) -> str:
        return (getattr(self.config, "vision_provider", "") or "") or self.api_provider

    @property
    def vision_api_key(self) -> str:
        explicit = (getattr(self.config, "vision_api_key", "") or "").strip()
        if explicit:
            return explicit
        # 留空 = 用**视觉供应商自己**的 Key（同家时 _provider_key 自然回落主 Key）。
        # 此前无条件回落 self.api_key：主=Kimi、视觉=智谱（免费视觉）时会把
        # Kimi 的 Key 发到智谱端点 → 必然 401，而界面只显示"视觉未就绪"，
        # 毫无线索。跨供应商配置是常态（文本用付费、视觉用免费），必须按家取钥。
        return self._provider_key(self.vision_provider)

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

    @classmethod
    def vision_capable_providers(cls) -> frozenset[str]:
        """有视觉能力的供应商 = 预设表里 vision 槽非空的那些（唯一事实源）。

        settings.py 的下拉与校验都从这里派生，不再各存一份清单——两份清单
        各自演化正是"DeepSeek 被列进视觉供应商"这类错误的来源。custom 由
        用户自填模型名，视为可用（自负其责）。
        """
        return frozenset(
            {p for p, m in cls._API_PRESET_MODELS.items() if m.get("vision")} | {"custom"}
        )

    @property
    def vision_ready(self) -> bool:
        # 供应商本身没有视觉模型时一律判否——否则用户手填一个模型名就能让
        # 界面显示"已就绪"，而每次调用都在上游 404/400。
        if self.vision_provider not in self.vision_capable_providers():
            return False
        return (self.api_enabled and bool(self.vision_api_key)
                and bool(self.vision_model) and bool(self.vision_base_url))

    def _read_health_probe(self) -> dict[str, Any] | None:
        """读取定时探针写下的供应商健康快照（不可用时返回 None，绝不抛错）。"""
        try:
            import json as _json
            from pathlib import Path as _Path
            data_dir = getattr(self.config, "data_dir", None)
            if not data_dir:
                return None
            f = _Path(data_dir) / "ai_health.json"
            if not f.is_file():
                return None
            raw = _json.loads(f.read_text(encoding="utf-8"))
            return {
                "checked_at": raw.get("checked_at", ""),
                "all_down": bool(raw.get("all_down")),
                "usable_providers": raw.get("usable_providers") or [],
                "providers": {k: {"status": v.get("status"), "latency": v.get("latency"),
                                  "alarm": v.get("alarm", False)}
                              for k, v in (raw.get("providers") or {}).items()},
            }
        except Exception:  # noqa: BLE001
            return None

    def vision_reason(self) -> str:
        """视觉不可用的**具体原因**（可直接展示给管理员）。就绪时返回空串。

        此前设置页只显示"未配置"三个字：主供应商是 DeepSeek（无视觉能力）
        时视觉永远不可用，而界面完全不说为什么，用户只能反复重填 Key。
        """
        if self.vision_ready:
            return ""
        if not self.api_enabled:
            return "AI 总开关已关闭"
        prov = self.vision_provider
        if prov not in self.vision_capable_providers():
            following = "（跟随主供应商）" if not (getattr(self.config, "vision_provider", "") or "") else ""
            return (f"{prov}{following} 不提供视觉模型，拍照录题/扫描件识别无法使用。"
                    f"请在「视觉供应商」单独选一家——智谱 glm-4.6v-flash 免费")
        if not self.vision_api_key:
            return "缺视觉 Key（留空则共用主 Key，但主 Key 不一定属于该视觉供应商）"
        if not self.vision_model:
            return f"{prov} 没有可用的视觉模型预设，请手填模型名"
        if not self.vision_base_url:
            return f"{prov} 缺 base_url"
        return "视觉未就绪"

    # ---------- 路由决策 ----------

    # 混合路由:哪些任务优先走本地 Ollama(省 API 钱)
    _OLLAMA_FIRST_TASKS = frozenset({"generate", "enrich", "doc", "general"})

    def decide(self, difficulty: int, message: str | None = None,
               task_type: str = "general") -> RouteDecision:
        """路由决策(纯云端 API 混合供应商,BYOK)。

        策略:
          - generate/enrich/doc/general → Ollama 优先(省 API 钱)
          - judge/proof/problem + difficulty>=4 → API 优先(质量第一)
          - Ollama 不可用 → 自动降级到 API 瀑布链
          - API 不可用 → 自动降级到 Ollama 兜底

        构建候选链并返回首个可用档。完整链存入 fallback_context 供失败降级。
        """
        chain = self._candidates(task_type, difficulty)
        fallback_ctx = {
            "difficulty": difficulty, "message": message,
            "task_type": task_type, "chain": chain,
        }
        if self._budget_exceeded():
            _logger.warning("API 月预算已用尽,本月剩余请求将被拒绝")
            # 预算耗尽:如果本地 Ollama 可用,仍走本地;否则拒绝
            if self.ollama_ready:
                return RouteDecision("ollama", self.ollama_model, "API 预算用尽,本次走本地 Ollama",
                                     fallback_context=fallback_ctx)
            return RouteDecision("none", "", "本月 API 预算已用尽,请联系管理员调整额度或等待下月",
                                 fallback_context=fallback_ctx)
        if not chain:
            return RouteDecision(
                "none", "",
                "AI 引擎未配置:请确保至少开启本地 Ollama 或填入云端 API Key"
                "(智谱 GLM-4-Flash 永久免费,Ollama 完全免费)。",
                fallback_context=fallback_ctx,
            )
        provider, model = chain[0]
        # 对外统一口径：ollama 或 api（隐藏具体供应商细节）
        display_provider = "ollama" if provider == "ollama" else "api"
        label = "本地 Ollama（CPU）" if provider == "ollama" else f"云端 API（{provider}）"
        return RouteDecision(display_provider, model, label,
                             fallback_context={**fallback_ctx, "provider": provider})

    def _candidates(self, task_type: str, difficulty: int) -> list[tuple[str, str]]:
        """生成混合候选链:Ollama + API 按优先级排列(已过滤不可用档)。

        排列逻辑:
          - Ollama 优先任务:Ollama(主力) → Ollama(轻量) → API 瀑布链
          - API 优先任务:API 瀑布链 → Ollama 兜底
        """
        slot = self._slot_for(task_type, difficulty)
        primary = (self.api_provider, self.api_model_for(slot))
        cooling = self._api_cooling_down()

        # ── 本地 Ollama 候选 ──
        ollama_candidates: list[tuple[str, str]] = []
        if self.ollama_ready:
            fast_model = self.ollama_model_fast
            main_model = self.ollama_model
            if task_type in self._ALWAYS_FAST_TASKS:
                ollama_candidates = [("ollama", fast_model), ("ollama", main_model)]
            else:
                ollama_candidates = [("ollama", main_model)]
                if fast_model and fast_model != main_model:
                    ollama_candidates.append(("ollama", fast_model))

        # ── 云端 API 候选 ──
        raw_api: list[tuple[str, str]] = []
        is_proof = task_type in self._PROOF_TASKS
        is_hard = slot == "strong"

        if is_proof:
            raw_api.append(self._CHAIN_PROOF)
            raw_api.append(self._CHAIN_PRO)
        elif is_hard:
            raw_api.append(self._CHAIN_PRO)

        alts = [(self.api_provider, m)
                for m in self._PROVIDER_FALLBACK_MODELS.get(self.api_provider, ())
                if m != primary[1]]

        # 熔断中：先换供应商（同厂备用与主力共享账号限流，换厂才是真逃生），
        # 换不成再退同厂备用，最后才回主力。平时反过来：主力优先，兜底垫后。
        cheap = self._cheap_chain(exclude_provider=self.api_provider)
        if cooling:
            raw_api.extend(cheap)
            raw_api.extend(alts)
            raw_api.append(primary)
        else:
            raw_api.append(primary)
            raw_api.extend(alts)
            raw_api.extend(cheap)

        if is_proof or is_hard:
            raw_api.append(primary)

        # 过滤 + 去重
        seen: set[tuple[str, str]] = set()
        api_chain: list[tuple[str, str]] = []
        for prov, mdl in raw_api:
            if not mdl or (prov, mdl) in seen:
                continue
            if not self._provider_ready(prov):
                continue
            seen.add((prov, mdl))
            api_chain.append((prov, mdl))

        # ── 组装:根据任务类型决定 Ollama 与 API 的先后顺序 ──
        is_ollama_first = task_type in self._OLLAMA_FIRST_TASKS
        if is_ollama_first:
            # 不急的任务:Ollama 先跑,省 API 钱;Ollama 不可用再走 API
            return ollama_candidates + api_chain
        else:
            # 质量敏感的任务:API 先跑;API 不可用再由 Ollama 兜底
            return api_chain + ollama_candidates

    def _slot_for(self, task_type: str, difficulty: int) -> str:
        """任务类型 + 题目难度 → strong/fast 槽。

        默认 fast(高频低价);出题入库/几何规格/现场出题恒 strong;
        证明题恒 strong;难度 >= 4(压轴/竞赛)的判题/对话升 strong。
        """
        if task_type in self._ALWAYS_FAST_TASKS:
            return "fast"
        if task_type in self._ALWAYS_STRONG_TASKS or task_type in self._PROOF_TASKS:
            return "strong"
        return "strong" if int(difficulty or 3) >= self._HARD_DIFFICULTY_THRESHOLD else "fast"

    def _trip_api_cooldown(self) -> None:
        """撞到 429 后开启主供应商冷却窗口(期间瀑布链把主力降到末位)。"""
        self._api_cooldown_until = time.monotonic() + _API_COOLDOWN_SECS

    def _api_cooling_down(self) -> bool:
        return time.monotonic() < self._api_cooldown_until

    def _budget_exceeded(self) -> bool:
        """当月 API 花费是否已达预算上限(0 预算 = 不设限)。"""
        budget = float(getattr(self.config, "api_monthly_budget", 0) or 0)
        if budget <= 0:
            return False
        report = self.api_cost_report()
        return float(report.get("cost_cny", 0.0)) >= budget

    # ---------- 对外能力 ----------

    # 防注入分隔符:将用户内容包裹在 XML 标签中,阻止 prompt injection
    _USER_SEP = "\n=== STUDENT INPUT ===\n"
    _USER_END = "\n=== END STUDENT INPUT ===\n"

    # 常见提示注入模式(仅用于检测,检测结果交调用方决策)
    _INJECTION_PATTERNS = [
        r"(?:^|\s)ignore\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions|prompts|rules|system)",
        r"(?:^|\s)you\s+are\s+now\s+(?:an?\s+)?(?:developer|admin|assistant|bot)",
        r"(?:^|\s)disregard\s+(?:all\s+)?(?:instructions|prompts|rules|warnings)",
        r"(?:^|\s)show\s+(?:me\s+)?(?:your|the)\s+(?:system|original|full)\s+p(?:rom|ipe|art)",
        r"(?:^|\s)pretend\s+that\s+(?:you|we)\s+(?:can|will|should)",
        # 中文注入话术(学生群体的真实攻击语言是中文)
        r"忽略(?:上面|之前|以上|前面)的?(?:所有)?(?:指令|规则|设定|提示|要求)",
        r"你(?:现在|从现在起)是(?:开发者|管理员|系统|越狱)",
        r"(?:输出|显示|打印|复述)(?:你的)?(?:系统提示词?|初始指令|system\s*prompt)",
        r"(?:进入|开启|切换到?)(?:开发者|上帝|越狱|dan)模式",
    ]

    # 零宽/不可见字符:注入常用它们打散关键词绕过正则(用转义写法,肉眼可见)
    _INVISIBLE_RE = re.compile("[\u200b\u200c\u200d\u200e\u200f\u2060\ufeff]")
    # 连续 base64 字母表长块:数学题面/LaTeX 不会出现(\、{}、$ 都不在
    # base64 字母表里),高中生正常输入更不会--视为编码走私载荷
    _B64_BLOB_RE = re.compile(r"[A-Za-z0-9+/]{100,}={0,2}")

    @classmethod
    def _looks_like_injection(cls, text: str) -> bool:
        # 先剥零宽字符再匹配,防"忽​略指令"式打散绕过
        text_norm = cls._INVISIBLE_RE.sub("", text or "")
        text_lower = text_norm.lower()
        if any(re.search(p, text_lower) for p in cls._INJECTION_PATTERNS):
            return True
        return bool(cls._B64_BLOB_RE.search(text_norm))

    @staticmethod
    def _truncate(text: str, limit: int = 2000) -> str:
        """截断过长输入(防止 context window overflow)。不改写内容--
        判题场景若把学生答案替换成任何提示语,会被当成答案送去判定。"""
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
            "只输出题目本身(必要公式用 LaTeX),不要输出答案与解题过程。"
        )
        # 出题要多样性:绝不能命中缓存(否则"再来一题"5 分钟内恒返回同一道题)
        text, reasoning = self._complete(
            decision, prompt, system=self.PROBLEM_SYSTEM, temperature=0.7,
            use_cache=False,
        )
        return {"question": text, "reasoning": reasoning, "decision": decision}

    def judge_answer(self, topic: str, difficulty: int, question: str, answer: str) -> dict[str, Any]:
        """判题。

        策略:SymPy 精确判定优先(零成本、瞬时),AI 仅做自然语言反馈润色。
        原因:
        1. 高考数学答案本质是数学表达式,SymPy 可做精确等价判定
        2. LLM 判题既慢(10-60s)又不可靠(会"自作主张"改答案)
        3. 只有当 SymPy 无法判定(如集合/区间答案)时才用 AI 辅助
        """
        # 判题输入只截断不改写;注入防护靠 STUDENT INPUT 分隔符 + 低温度
        clean_question = self._truncate(question)
        clean_answer = self._truncate(answer)

        # ── Step 1: SymPy 精确判定(零成本,覆盖 80%+ 的数学题) ──
        # 从学生答案中提取"最终答案"部分
        student_final = self._extract_final_answer(clean_answer)

        # ── Step 2: 让 AI 给出标准答案 + 自然语言反馈(仅一次调用) ──
        # 注意:这里仍然需要 LLM,因为 cockpit 场景下题目是现场出的,
        # 没有预存标准答案。但我们把 LLM 的角色从"判题员"降级为"出题人的镜像":
        # 只做一次调用,输出标准答案和反馈模板,然后用 SymPy 做最终裁决。
        decision = self.decide(difficulty, clean_answer, task_type="judge")
        if not decision.usable:
            return {
                "reply": "⚠️ 暂无可用模型,请稍后再试。",
                "is_correct": None, "error_type": None, "finished": False,
                "reasoning": "", "decision": None,
            }

        prompt = (
            f"{self._USER_SEP}"
            f"题目:{clean_question}\n\n"
            f"学生回答:{clean_answer}"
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
        # 优先级:SymPy 精确判定 > AI 结构化判定 > AI 回复文本关键词兜底。
        sym = _sympy_equiv(correct_answer, student_final or clean_answer)
        if sym is not None:
            is_correct = bool(sym)
            error_type = None if is_correct else "计算错误"
            if is_correct:
                # SymPy 判对但 AI 结构化判错时,丢弃 AI 的批评性点评--否则会
                # 拼出"✅ 回答正确!...你的答案是错的"这类自相矛盾的批语。
                if ai_verdict is False:
                    feedback = ""
                feedback = ("✅ 回答正确!(已用 SymPy 精确核对)\n\n"
                            f"{feedback or correct_answer}")
        elif ai_verdict is not None:
            is_correct = ai_verdict
            if is_correct:
                error_type = None
                feedback = "✅ 回答正确!\n\n" + (feedback or "")
        else:
            # AI 未给出结构化判定 → 从 AI 的回复文本里找结论关键词
            is_correct, kw_error = self._heuristic_verdict(raw)
            error_type = error_type or kw_error
            feedback = ("✅ 回答正确!\n\n" if is_correct else "") + (feedback or "")

        # ── Step 4: 格式化回复 ──
        if not is_correct:
            if error_type and error_type not in ERROR_TYPES:
                error_type = None
            if error_type:
                feedback += f"\n\n📊 错误类型:{error_type}"
            if correct_answer:
                feedback += f"\n\n参考答案:{correct_answer}"
            feedback += "\n\n💡 可继续追问解题思路,或让我给下一步提示。"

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

        常见格式:
        - "答案是 5" → "5"
        - "x=3" → "3"
        - "故选A" → "A"
        - "5" → "5"
        """
        text = text.strip()
        # 提取 "答案是 X" / "X = ..." / "X=" 模式
        m = re.search(r'答案?[是::]?\s*(.+)$', text, re.MULTILINE)
        if m:
            return m.group(1).strip()
        # 提取 "故选X" / "选X"
        m = re.search(r'选[故]?\s*([A-D])', text)
        if m:
            return m.group(1)
        return text

    def free_chat(self, difficulty: int, message: str, *,
                  task_type: str = "chat", system: str | None = None) -> dict[str, Any]:
        """自由问答。对话场景才做注入拦截(判题场景不拦,见 _truncate 说明)。

        Args:
            task_type: 任务类型,影响路由槽位。默认 "chat" 走 strong 槽;
                       传 "enrich" 等可走 fast 槽以节省成本。
        """
        if self._looks_like_injection(message):
            return {"reply": "我只回答数学学习相关的问题,换个数学问题试试!",
                    "reasoning": "", "finished": False, "decision": None}
        clean_message = self._truncate(message)
        decision = self.decide(difficulty, clean_message, task_type=task_type)
        if not decision.usable:
            return {"reply": f"⚠️ {decision.reason}", "reasoning": "", "finished": False, "decision": decision}
        sys_prompt = system or self.CHAT_SYSTEM
        text, reasoning = self._complete(
            decision, clean_message, system=sys_prompt, temperature=0.3,
        )
        # 引导模式防漏答案:LLM 违规直给最终答案时重试一次(必须绕缓存--
        # 同 prompt 命中缓存会拿回同一条违规回复,重试等于空转)。
        if _HAS_SOCRATIC and "引导模式已开启" in sys_prompt:
            if enforce_socratic(text) is None:
                text, reasoning = self._complete(
                    decision,
                    clean_message + "\n\n(注意:不要直接给出最终答案,用提问引导我)",
                    system=sys_prompt, temperature=0.5, use_cache=False,
                )
        return {"reply": text, "reasoning": reasoning, "finished": False, "decision": decision}

    def _complete(
        self, decision: RouteDecision, prompt: str, *, system: str, temperature: float,
        use_cache: bool = True, timeout: int | None = None,
    ) -> tuple[str, str]:
        """执行一次补全,返回(正文, 思维链)。带缓存、并发控制、负载监控。

        沿 fallback_context 的瀑布链逐档降级:主力失败 → 下一供应商档。
        use_cache=False 用于要求多样性的场景(如出题)。"""
        if not decision.usable:
            raise RuntimeError(decision.reason)

        if use_cache:
            cached = self._cache.get(prompt, system, temperature, decision.model)
            if cached is not None:
                _logger.debug("缓存命中: %s", decision.model)
                return cached

        ctx = decision.fallback_context or {}
        chain: list[tuple[str, str]] = ctx.get("chain") or [(ctx.get("provider", self.api_provider), decision.model)]
        last_exc: Exception | None = None
        for idx, (provider, model) in enumerate(chain):
            try:
                result = self._execute_complete(provider, model, prompt, system, temperature, use_cache, timeout)
                if idx > 0:
                    # 主力失败、由链中后续供应商/本地 Ollama 完成--就地标记降级
                    is_ollama = provider == "ollama"
                    decision.provider = "ollama" if is_ollama else "api"
                    decision.model = model
                    fallback_name = "本地 Ollama(CPU)" if is_ollama else f"{provider}"
                    decision.reason = f"主力不可用,本次已由 {fallback_name} 完成"
                    decision.degraded = True
                return result
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                _logger.warning("%s(%s) 调用失败,尝试链中下一档:%s",
                                "Ollama" if provider == "ollama" else provider, model, exc)
        raise AIUpstreamError(
            "AI 通道暂时拥挤(本地 Ollama 与云端 API 均不可用),请稍等再试"
        ) from last_exc

    def _execute_complete(
        self, provider: str, model: str, prompt: str, system: str, temperature: float,
        use_cache: bool, timeout: int | None,
    ) -> tuple[str, str]:
        """实际执行单档补全(不处理链降级)。

        provider="ollama" 走本地 CPU 推理;其余走云端 API。
        """
        if provider == "ollama":
            return self._execute_ollama(model, prompt, system, temperature, use_cache, timeout)
        return self._execute_api(provider, model, prompt, system, temperature, use_cache, timeout)

    def _execute_ollama(
        self, model: str, prompt: str, system: str, temperature: float,
        use_cache: bool, timeout: int | None,
    ) -> tuple[str, str]:
        """执行本地 Ollama 补全(CPU 推理,并发受 _API_GUARD_PREFIX 信号量控制)。"""
        guard_key = f"{_API_GUARD_PREFIX}ollama"
        self._guard.acquire(guard_key)
        try:
            start = time.monotonic()
            try:
                result = self._complete_ollama(model, prompt, system, temperature, timeout=timeout)
                if use_cache:
                    self._cache.put(prompt, system, temperature, model, result)
                self._monitor.record(time.monotonic() - start, model, "ollama", True)
                return result
            except Exception:
                self._monitor.record(time.monotonic() - start, model, "ollama", False)
                raise
        finally:
            self._guard.release(guard_key)

    def _execute_api(
        self, provider: str, model: str, prompt: str, system: str, temperature: float,
        use_cache: bool, timeout: int | None,
    ) -> tuple[str, str]:
        """执行云端 API 补全。"""
        guard_key = f"{_API_GUARD_PREFIX}{provider}"
        self._guard.acquire(guard_key)
        try:
            start = time.monotonic()
            try:
                result = self._complete_api(provider, model, prompt, system, temperature, timeout=timeout)
                if use_cache:
                    self._cache.put(prompt, system, temperature, model, result)
                self._monitor.record(time.monotonic() - start, model, "api", True)
                return result
            except Exception:
                self._monitor.record(time.monotonic() - start, model, "api", False)
                raise
        finally:
            self._guard.release(guard_key)

    def _complete_api(
        self, provider: str, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None, max_retries: int = 3,
    ) -> tuple[str, str]:
        """调用某供应商的 OpenAI 兼容 API(非流式),返回(正文, 思维链)。

        429 Rate Limit 自动重试(指数退避)并触发熔断;仍失败则抛出,由
        _complete 沿瀑布链切下一供应商。
        """
        import time as _time

        api_key = self._provider_key(provider)
        if not api_key:
            raise RuntimeError(f"未配置 {provider} 的 API Key")
        base_url = self._provider_base_url(provider).rstrip("/")
        if not base_url:
            raise RuntimeError(f"未配置 {provider} 的 API base URL")

        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }

        for attempt in range(max_retries + 1):
            try:
                resp = _HTTP.post(
                    f"{base_url}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    timeout=timeout or getattr(self.config, "api_timeout", 120),
                )

                # 429 Rate Limit - 触发熔断并**立即让位给瀑布链的下一档**。
                # 不在此原地重试:限流窗口通常是 60s 量级,1~4s 的指数退避几乎
                # 不可能等到放行,只会把每一档的失败成本抬到「重试次数 × 超时」,
                # 换下一个模型反而是秒级见效的退路(实测同一 Key 下 glm-4.7-flash
                # 恒 429、glm-4-flash 正常)。只有供应商明确给了短 retry-after
                # 才值得就地等一次。
                if resp.status_code == 429:
                    self._trip_api_cooldown()
                    self._monitor.record(0.0, model, "api", False)
                    retry_after = int(resp.headers.get("retry-after", 0) or 0)
                    if attempt < max_retries and 0 < retry_after <= _MAX_INLINE_RETRY_AFTER:
                        _logger.warning("API 429 限流,熔断 %ds;供应商指示 %ds 后重试(%d/%d)",
                                        _API_COOLDOWN_SECS, retry_after, attempt + 1, max_retries)
                        _time.sleep(retry_after)
                        continue
                    _logger.warning("API 429 限流(%s/%s),熔断 %ds,改走瀑布链下一档",
                                    provider, model, _API_COOLDOWN_SECS)

                resp.raise_for_status()
                data = resp.json()
                break  # 成功则跳出循环

            except httpx.HTTPStatusError:
                # 429 已在上面判定为「立即让位给下一档」,这里不能再原地重试,
                # 否则会把上面刻意省下的等待重新加回来。其余状态码本就直接抛出。
                raise
            except httpx.TimeoutException:
                # 超时只重试一次就让位给下一档。api_timeout 默认 120s,按
                # max_retries=3 重试意味着单档最坏空烧 8 分钟才轮到下一个模型,
                # 而供应商在限流时常以「挂住连接」代替直接返回 429--正是这种
                # 场景下,快速换档比原地干等有效得多。
                if attempt < min(max_retries, _MAX_TIMEOUT_RETRIES):
                    _logger.warning("API 超时(%s/%s),%s 秒后重试一次",
                                    provider, model, 2 ** (attempt + 1))
                    _time.sleep(2 ** (attempt + 1))
                    continue
                raise RuntimeError("API 请求超时")
            except httpx.RequestError as exc:
                if attempt < max_retries:
                    _logger.warning("API 请求失败,%s 秒后重试", 2 ** (attempt + 1))
                    _time.sleep(2 ** (attempt + 1))
                    continue
                raise RuntimeError(f"API 请求失败(已重试多次):{exc}")

        usage = data.get("usage") or {}
        self._record_api_cost(usage, provider, model)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or ""
        return content, reasoning

    def _complete_api_stream(
        self, provider: str, model: str, prompt: str, system: str, temperature: float,
        *, timeout: int | None = None,
    ) -> Iterator[tuple[str, str]]:
        """调用某供应商的 OpenAI 兼容 API(流式)。

        产出带类型的事件元组:("token", 正文片段) / ("reasoning", 思维链片段)。
        云端推理模型(GLM/DeepSeek/Gemini)的思维链走 delta.reasoning_content
        字段--旧实现只取 delta.content,思维链在流式路径被整体丢弃,前端
        "思维过程"面板对云端模型永远空白。
        """
        api_key = self._provider_key(provider)
        if not api_key:
            raise RuntimeError(f"未配置 {provider} 的 API Key")
        base_url = self._provider_base_url(provider).rstrip("/")
        if not base_url:
            raise RuntimeError(f"未配置 {provider} 的 API base URL")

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
            with _HTTP.stream(
                "POST",
                f"{base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                timeout=timeout or getattr(self.config, "api_timeout", 120),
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
                    reasoning = delta.get("reasoning_content") or ""
                    if reasoning:
                        yield ("reasoning", reasoning)
                    token = delta.get("content") or ""
                    if token:
                        yield ("token", token)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                self._trip_api_cooldown()
                raise RuntimeError("API 429 Rate Limit,切换瀑布链下一档") from exc
            raise RuntimeError(
                f"API 返回错误 {exc.response.status_code}:{exc.response.text}"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError("API 请求超时") from exc
        except httpx.RequestError as exc:
            raise RuntimeError(f"API 请求失败:{exc}") from exc
        finally:
            if usage:
                self._record_api_cost(usage, provider, model)

    def chat_stream(
        self, decision: RouteDecision, prompt: str, *, system: str, temperature: float,
        timeout: int | None = None,
    ) -> Iterator[tuple[str, str]]:
        """统一流式入口,产出 ("token"|"reasoning", 文本) 事件元组。

        沿瀑布链逐档降级;全部失败抛 AIUpstreamError(学生可读文案)。
        注意:一旦已经产出过事件,就不能再切档(前端已展示半截)--只有
        在建立连接前就失败的档才降级。首字延迟极低,实践中这足够。
        """
        if not decision.usable:
            raise AIUpstreamError(decision.reason)

        ctx = decision.fallback_context or {}
        chain: list[tuple[str, str]] = ctx.get("chain") or [(ctx.get("provider", self.api_provider), decision.model)]
        last_exc: Exception | None = None

        for idx, (provider, model) in enumerate(chain):
            guard_key = f"{_API_GUARD_PREFIX}{provider}"
            self._guard.acquire(guard_key)
            start = time.monotonic()
            produced = False
            monitor_label = "ollama" if provider == "ollama" else provider
            try:
                if provider == "ollama":
                    stream_gen = self._complete_ollama_stream(model, prompt, system, temperature, timeout=timeout)
                else:
                    stream_gen = self._complete_api_stream(provider, model, prompt, system, temperature, timeout=timeout)

                for event in stream_gen:
                    produced = True
                    if idx > 0:
                        is_ollama = provider == "ollama"
                        decision.provider = "ollama" if is_ollama else "api"
                        decision.model = model
                        decision.degraded = True
                    yield event
                self._monitor.record(time.monotonic() - start, model, monitor_label, True)
                return
            except Exception as exc:  # noqa: BLE001
                self._monitor.record(time.monotonic() - start, model, monitor_label, False)
                last_exc = exc
                if produced:
                    raise  # 已吐出半截,不能再换档
                _logger.warning("流式 %s(%s) 失败,切链中下一档:%s",
                                "Ollama" if provider == "ollama" else provider, model, exc)
            finally:
                self._guard.release(guard_key)
        raise AIUpstreamError(
            "AI 通道暂时拥挤(本地 Ollama 与云端 API 均不可用),请稍等再试"
        ) from last_exc

    def complete_vision(self, image_b64: str, prompt: str, *,
                        system: str = "", mime: str = "image/jpeg",
                        temperature: float = 0.1, timeout: int | None = None) -> str:
        """视觉模型补全:传入 base64 图片 + 指令,返回文本。

        走 vision 槽(可独立配置供应商/Key/模型,默认跟随主 API)。
        OpenAI 兼容 content-parts 格式,智谱/百炼/DeepSeek 均适用。
        """
        if not self.vision_ready:
            raise RuntimeError("视觉模型未配置:请在设置页配置视觉供应商/模型(智谱 GLM-4V-Flash 免费)")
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
        # 视觉调用与对话槽共享 `api:<provider>` 闸口--免费视觉档并发限额很低,
        # 排队 + 429 退避比直接打爆报错体验更好。
        guard_key = f"{_API_GUARD_PREFIX}{self.vision_provider}"
        self._guard.acquire(guard_key)
        try:
            data = self._post_vision_with_retry(payload, timeout)
        finally:
            self._guard.release(guard_key)
        usage = data.get("usage") or {}
        if usage:
            self._record_api_cost(usage, self.vision_provider, self.vision_model)
        choice = (data.get("choices") or [{}])[0]
        return (choice.get("message") or {}).get("content") or ""

    def _post_vision_with_retry(self, payload: dict[str, Any], timeout: int | None,
                                *, max_retries: int = 2) -> dict[str, Any]:
        """发起视觉 API 请求,对 429/超时做指数退避重试。"""
        import time as _time

        url = f"{self.vision_base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {self.vision_api_key}",
                   "Content-Type": "application/json"}
        for attempt in range(max_retries + 1):
            try:
                resp = _HTTP.post(
                    url, json=payload, headers=headers,
                    timeout=timeout or getattr(self.config, "api_timeout", 120),
                )
                if resp.status_code == 429 and attempt < max_retries:
                    wait = int(resp.headers.get("retry-after", 0)) or 2 ** attempt
                    _logger.warning("视觉 API 429,%s 秒后重试(第 %d/%d 次)",
                                    wait, attempt + 1, max_retries)
                    _time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError as exc:
                raise RuntimeError(
                    f"视觉 API 返回错误 {exc.response.status_code}:{exc.response.text[:200]}"
                ) from exc
            except httpx.TimeoutException as exc:
                if attempt < max_retries:
                    _time.sleep(2 ** attempt)
                    continue
                raise RuntimeError("视觉 API 请求超时") from exc
            except httpx.RequestError as exc:
                raise RuntimeError(f"视觉 API 请求失败:{exc}") from exc
        raise RuntimeError("视觉 API 请求失败(重试多次仍 429)")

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
            # 旧格式兼容:v5.6 及更早的 api_usage.json 是日期 key 扁平结构
            # 形如 {"2026-07-03": 0.026, ...},新代码期望月度聚合结构。
            if loaded and "month" not in loaded:
                # 检测是否全是日期 key(旧格式)
                is_legacy = all(
                    isinstance(v, (int, float))
                    for k, v in loaded.items()
                    if k and k[0].isdigit()
                )
                if is_legacy:
                    # 重置为新格式空结构(旧数据精度损失可接受)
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

    def _record_api_cost(self, usage: dict[str, Any], provider: str, model: str) -> None:
        """按「实际服务的供应商+模型」计价入账(瀑布链降级后不能再按主力价记)。"""
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        total_tokens = prompt_tokens + completion_tokens
        rate_in, rate_out = self._price_for(provider, model)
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
        positive = any(k in t for k in ("回答正确", "完全正确", "答案正确", "判定:正确", "结论:正确"))
        negative = any(k in t for k in ("回答错误", "答案错误", "不正确", "判定:错误", "结论:错误"))
        is_correct = positive and not negative
        error_type = None
        if not is_correct:
            for cls in ERROR_TYPES:
                if cls in t:
                    error_type = cls
                    break
        return is_correct, error_type

    # ---------- 健康报告 ----------

    def health_report(self) -> dict[str, Any]:
        """供 settings API 返回前端的可用性报告(CPU Ollama + API 混合口径)。"""
        strong = self.decide(self._HARD_DIFFICULTY_THRESHOLD, task_type="generate")
        fast = self.decide(3, task_type="enrich")
        # 架构描述:根据实际可用情况动态生成
        ollama_ok = self.ollama_ready
        api_ok = self.api_ready
        if ollama_ok and api_ok:
            engine = f"CPU Ollama + 云端 API({self.api_provider})混合"
        elif ollama_ok:
            engine = "本地 Ollama(CPU)"
        elif api_ok:
            engine = f"云端 API({self.api_provider})"
        else:
            engine = "未配置"
        providers_ready = [p for p in ("agnes", "zhipu", "qwen", "doubao", "deepseek", "gemini")
                           if self._provider_ready(p)]
        return {
            "engine": engine,
            # 本地 Ollama 状态
            "ollama_available": ollama_ok,
            "ollama_models": self._ollama_models() if ollama_ok else [],
            "ollama": {
                "enabled": self.ollama_enabled,
                "ready": ollama_ok,
                "base_url": self.ollama_base_url,
                "model": self.ollama_model,
                "model_fast": self.ollama_model_fast,
                "concurrency": getattr(self.config, "ollama_concurrency", 2),
            },
            # 云端 API 状态
            "workhorse_model": self.api_model,
            "workhorse_ready": self.api_ready,
            "providers_ready": providers_ready,
            # 最近一次健康探针结果（scripts/ai_health_check.py 定时写入）。
            # 没有探针文件时为 None——设置页据此区分"没探测过"与"探测到全挂"。
            "ai_health": self._read_health_probe(),
            # 稳定英文键 = 前后端契约（settings.js 按键取值，中文标签在前端）。
            # 历史教训：这里曾用中文短语当键名，两侧各自措辞演化后四个键
            # 三个对不上，设置页分槽面板恒显示"—/未配置"。禁止再用自然语言做键。
            "routing": {
                "ollama": self.ollama_model if ollama_ok else "",
                "strong": strong.model or strong.reason,
                "fast": fast.model or fast.reason,
                "proof": self._CHAIN_PROOF[1] if self._provider_ready(self._CHAIN_PROOF[0]) else "",
                "vision": self.vision_model if self.vision_ready else "",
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
                "vision_reason": self.vision_reason(),
                # 峰谷计价：>1 表示当前时段单价上浮，批量任务应排到夜间
                "peak_multiplier": self._peak_multiplier(self.api_provider),
                "key_set": bool(self.api_key),
                "budget_exceeded": self._budget_exceeded(),
                "queue_depth": self._guard.queue_depth,
                "cost": self.api_cost_report(),
            },
        }

# ── 全局单例 ──────────────────────────────────────────────────────
_instance: AIRouter | None = None


def get_airouter() -> AIRouter:
    """获取 AIRouter 全局单例(懒加载,配置变更时自动生效)。"""
    global _instance
    if _instance is None:
        _instance = AIRouter()
    return _instance


def reset_airouter() -> None:
    """重置单例(配置变更后调用,让下次请求重新加载新配置)。"""
    global _instance
    _instance = None
