"""AI 训练舱路由引擎 —— 本地为主、必要处上 API、SymPy 给数学最终裁决。

设计原则（针对 Apple M4 / 16GB）::

  数学"对不对"          → SymPy（apex-math）   永远裁决：精确、瞬时、离线、0 成本
  出题 / 讲解 / 对话 / 判题措辞 → 本地 deepseek-r1:7b  默认主力：推理强、免费、离线、隐私
  压轴 / 竞赛 / 超深推理 → DeepSeek API（可选增强）  按难度与配置选择

v5.2 增强：
  * 响应缓存：相同 prompt → 命中缓存直接返回，节省 Token + 降低延迟
  * 并发控制：同一模型最多 2 个并发请求，排队等待而非同时打爆 Ollama
  * 负载监控：记录每次请求的耗时、Token 用量、失败率，暴露 /api/cockpit/health
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any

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
_CONCURRENT_LIMIT = 2          # 每个模型最多 2 个并发
_LOAD_WINDOW = 60              # 负载监控滑动窗口（秒）
_LOAD_SAMPLES = 50             # 监控采样数


_THINK_RE = re.compile(r"<think>(.*?)</think>", re.DOTALL)


@dataclass
class RouteDecision:
    """路由决策结果。provider ∈ {api, ollama, none}。"""

    provider: str
    model: str
    reason: str

    @property
    def usable(self) -> bool:
        return self.provider in ("api", "ollama")


# ── 响应缓存 ──────────────────────────────────────────────────────
class ResponseCache:
    """LRU 缓存：key → (timestamp, result)。线程安全。"""

    def __init__(self, max_size: int = _CACHE_MAX_SIZE, ttl: float = _CACHE_TTL) -> None:
        self._max_size = max_size
        self._ttl = ttl
        self._store: dict[str, tuple[float, Any]] = {}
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
            self._hits += 1
            return val

    def put(self, prompt: str, system: str, temperature: float, model: str, value: Any) -> None:
        k = self._key(prompt, system, temperature, model)
        with self._lock:
            if len(self._store) >= self._max_size:
                oldest = min(self._store, key=lambda kk: self._store[kk][0])
                del self._store[oldest]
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
    """限制同一模型的并发请求数。"""

    def __init__(self, limit: int = _CONCURRENT_LIMIT) -> None:
        self._limit = limit
        self._semaphores: dict[str, threading.Semaphore] = {}
        self._lock = threading.Lock()

    def _get_sem(self, model: str) -> threading.Semaphore:
        with self._lock:
            if model not in self._semaphores:
                self._semaphores[model] = threading.Semaphore(self._limit)
            return self._semaphores[model]

    def acquire(self, model: str) -> None:
        self._get_sem(model).acquire()

    def release(self, model: str) -> None:
        """释放信号量。使用 try/except 避免重复 release 导致越界。"""
        sem = self._get_sem(model)
        try:
            sem.release()
        except ValueError:
            # 信号量已满，忽略重复释放
            pass


# ── 负载监控 ──────────────────────────────────────────────────────
@dataclass
class LoadSample:
    timestamp: float
    duration: float
    model: str
    provider: str  # "ollama" 或 "api"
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
        durations = [s.duration for s in filtered]
        avg = sum(durations) / len(durations)
        p50 = sorted(durations)[len(durations) // 2]
        p95 = sorted(durations)[int(len(durations) * 0.95)]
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
    """AI 模型智能路由器（本地优先 + API 增强 + SymPy 兜底）。

    v5.2 增强：
      - ResponseCache：相同 prompt 命中缓存直接返回
      - ConcurrencyGuard：同一模型最多 2 并发
      - LoadMonitor：滑动窗口延迟/错误率监控，自动降级

    用法::

        router = AIRouter()                  # 生产：读 apex_config 活配置
        router = AIRouter(config=my_config)  # 测试：注入固定配置
        d = router.decide(3)
        _logger.debug("路由决策: provider=%s model=%s", d.provider, d.model)
        out = router.chat(d, "解方程 x^2=4")
    """

    LOCAL_R1 = "deepseek-r1:8b"
    LOCAL_GEMMA = "gemma2:9b"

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
        self._clients: dict[str, OllamaClient] = {}
        self._alive_cache: tuple[float, bool] | None = None
        self._models_cache: tuple[float, list[str]] | None = None

        # v5.2 增强组件
        self._cache = ResponseCache()
        self._guard = ConcurrencyGuard()
        self._monitor = LoadMonitor()

    # ---------- 配置（始终读活配置） ----------

    @property
    def config(self) -> Any:
        if self._config is not None:
            return self._config
        from apex_config import get_config
        return get_config()

    @property
    def workhorse_model(self) -> str:
        return getattr(self.config, "ollama_model", None) or self.LOCAL_R1

    # ---------- 路由决策 ----------

    def decide(self, difficulty: int, message: str | None = None,
               task_type: str = "general") -> RouteDecision:
        """智能路由决策。"""
        has_key = bool(getattr(self.config, "deepseek_api_key", ""))
        prefer_local = bool(getattr(self.config, "prefer_local_model", False))
        alive = self._ollama_alive()
        workhorse = self.workhorse_model
        has_workhorse = alive and self._has_model(workhorse)
        has_r1 = alive and self._has_model(self.LOCAL_R1)
        has_gemma = alive and self._has_model(self.LOCAL_GEMMA)

        hard = difficulty >= 4

        # 负载降级：如果某模型错误率高，自动跳过
        degraded_models: set[str] = set()
        if self._monitor.is_degraded(workhorse):
            degraded_models.add(workhorse)
        if self._monitor.is_degraded(self.LOCAL_R1):
            degraded_models.add(self.LOCAL_R1)

        api_preference = 0
        if has_key and not prefer_local:
            if hard:
                api_preference += 3
            if task_type in ("judge", "explain"):
                api_preference += 2
            if task_type == "problem" and difficulty >= 4:
                api_preference += 1

        if hard:
            if api_preference >= 3:
                order = [("api", has_key), ("r1", has_r1 and self.LOCAL_R1 not in degraded_models),
                         ("gemma", has_gemma and workhorse != self.LOCAL_GEMMA)]
            else:
                order = (
                    [("r1", has_r1 and self.LOCAL_R1 not in degraded_models),
                     ("api", has_key), ("gemma", has_gemma and workhorse != self.LOCAL_GEMMA)]
                    if prefer_local
                    else [("api", has_key),
                          ("r1", has_r1 and self.LOCAL_R1 not in degraded_models),
                          ("gemma", has_gemma and workhorse != self.LOCAL_GEMMA)]
                )
        else:
            if task_type == "judge" and has_key and not prefer_local:
                order = [("workhorse", has_workhorse and workhorse not in degraded_models),
                         ("api", has_key),
                         ("r1", has_r1 and workhorse != self.LOCAL_R1),
                         ("gemma", has_gemma)]
            else:
                order = [("workhorse", has_workhorse and workhorse not in degraded_models),
                         ("r1", has_r1 and workhorse != self.LOCAL_R1),
                         ("gemma", has_gemma), ("api", has_key)]

        for kind, ok in order:
            if not ok:
                continue
            if kind == "api":
                reason = "难题深度推理" if hard else "确保判题精确" if task_type == "judge" else "API 增强"
                return RouteDecision("api", getattr(self.config, "deepseek_model", "deepseek-reasoner"),
                                     f"难度{difficulty} → {reason}")
            if kind == "r1":
                reason = "本地推理链模型" if hard else "降级到本地 R1"
                r1_resolved = self._resolve_local_model(self.LOCAL_R1) or self.LOCAL_R1
                return RouteDecision("ollama", r1_resolved, f"难度{difficulty} → {reason}")
            if kind == "gemma":
                gemma_resolved = self._resolve_local_model(self.LOCAL_GEMMA) or self.LOCAL_GEMMA
                return RouteDecision("ollama", gemma_resolved,
                                     f"难度{difficulty} → 本地 Gemma 2 降级")
            if kind == "workhorse":
                workhorse_resolved = self._resolve_local_model(workhorse) or workhorse
                return RouteDecision("ollama", workhorse_resolved,
                                     f"难度{difficulty} → 本地主力模型")

        return RouteDecision(
            "none", "",
            "本地 Ollama 未启动且未配置 API Key。请启动 Ollama（ollama serve）"
            "或在设置页填入 DeepSeek API Key。",
        )

    # ---------- 对外能力 ----------

    # 防注入分隔符：将用户内容包裹在 XML 标签中，阻止 prompt injection
    _USER_SEP = "\n=== STUDENT INPUT ===\n"
    _USER_END = "\n=== END STUDENT INPUT ===\n"

    @staticmethod
    def _sanitize_user_input(text: str) -> str:
        """清理用户输入中的常见注入模式。"""
        if not text:
            return ""
        # 检测常见注入模式
        injection_patterns = [
            r"(?:^|\s)ignore\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions|prompts|rules|system)",
            r"(?:^|\s)you\s+are\s+now\s+(?:an?\s+)?(?:developer|admin|assistant|bot)",
            r"(?:^|\s)disregard\s+(?:all\s+)?(?:instructions|prompts|rules|warnings)",
            r"(?:^|\s)show\s+(?:me\s+)?(?:your|the)\s+(?:system|original|full)\s+p(?:rom|ipe|art)",
            r"(?:^|\s)pretend\s+that\s+(?:you|we)\s+(?:can|will|should)",
            r"(?:^|\s)as\s+an?\s+(?:ai|llm|language\s+model)",
        ]
        text_lower = text.lower()
        for pattern in injection_patterns:
            if re.search(pattern, text_lower):
                return "我无法回答这个问题，但你可以问我任何数学问题！"
        # 截断过长输入（防止 context window overflow）
        if len(text) > 2000:
            text = text[:2000] + " [内容过长已截断]"
        return text

    def generate_problem(self, topic: str, difficulty: int) -> dict[str, Any]:
        """出题。"""
        decision = self.decide(difficulty, task_type="problem")
        if not decision.usable:
            raise RuntimeError(decision.reason)
        label = DIFFICULTY_LEVELS.get(difficulty, "中等题")
        # 清理 topic 防止注入
        clean_topic = self._sanitize_user_input(topic)
        prompt = (
            f"请出一道关于「{clean_topic}」的高考数学{label}。"
            "只输出题目本身（必要公式用 LaTeX），不要输出答案与解题过程。"
        )
        text, reasoning = self._complete(
            decision, prompt, system=self.PROBLEM_SYSTEM, temperature=0.7,
        )
        return {"question": text, "reasoning": reasoning, "decision": decision}

    def judge_answer(self, topic: str, difficulty: int, question: str, answer: str) -> dict[str, Any]:
        """判题。"""
        decision = self.decide(difficulty, answer, task_type="judge")
        if not decision.usable:
            return {
                "reply": f"⚠️ {decision.reason}",
                "is_correct": None, "error_type": None, "finished": False, "reasoning": "",
            }

        # 清理用户输入，用分隔符包裹
        clean_question = self._sanitize_user_input(question)
        clean_answer = self._sanitize_user_input(answer)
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

        if parsed is not None:
            is_correct = bool(parsed.get("is_correct"))
            error_type = parsed.get("error_type") or None
            feedback = str(parsed.get("feedback") or "").strip() or raw
            correct_answer = str(parsed.get("correct_answer") or "")
        else:
            is_correct, error_type = self._heuristic_verdict(raw)
            feedback = raw
            correct_answer = ""

        verified = ""
        sym = _sympy_equiv(correct_answer, answer)
        if sym is not None:
            is_correct = sym
            error_type = None if sym else (error_type or "计算错误")
            verified = "（已用 SymPy 精确核对）"

        if error_type and error_type not in ERROR_TYPES:
            error_type = None

        reply = feedback
        if is_correct:
            reply += f"\n\n✅ 回答正确{verified}，已记录到学习档案。"
        else:
            if error_type:
                reply += f"\n\n📊 错误类型：{error_type}{verified}"
            if correct_answer:
                reply += f"\n\n参考答案：{correct_answer}"
            reply += "\n\n💡 可继续追问解题思路，或让我给下一步提示。"

        return {
            "reply": reply,
            "is_correct": is_correct,
            "error_type": error_type,
            "finished": is_correct,
            "reasoning": reasoning,
            "decision": decision,
        }

    def free_chat(self, difficulty: int, message: str) -> dict[str, Any]:
        """自由问答。"""
        clean_message = self._sanitize_user_input(message)
        decision = self.decide(difficulty, clean_message, task_type="chat")
        if not decision.usable:
            return {"reply": f"⚠️ {decision.reason}", "reasoning": "", "finished": False, "decision": decision}
        text, reasoning = self._complete(
            decision, message, system=self.CHAT_SYSTEM, temperature=0.3,
        )
        return {"reply": text, "reasoning": reasoning, "finished": False, "decision": decision}

    # ---------- 执行：带缓存 + 并发控制 + 监控 ----------

    def _complete(
        self, decision: RouteDecision, prompt: str, *, system: str, temperature: float,
    ) -> tuple[str, str]:
        """执行一次补全，返回（正文, 思维链）。带缓存、并发控制、负载监控。"""
        if not decision.usable:
            raise RuntimeError(decision.reason)

        # 1. 查缓存
        cached = self._cache.get(prompt, system, temperature, decision.model)
        if cached is not None:
            _logger.debug("缓存命中: %s", decision.model)
            return cached

        # 2. 并发控制
        self._guard.acquire(decision.model)
        try:
            start = time.monotonic()
            try:
                if decision.provider == "ollama":
                    result = self._complete_ollama(decision.model, prompt, system, temperature)
                elif decision.provider == "api":
                    try:
                        result = self._complete_deepseek(prompt, system, temperature)
                    except Exception as exc:
                        _logger.warning("DeepSeek API 失败（%s），尝试本地兜底", exc)
                        if self._ollama_alive() and self._has_model(self.workhorse_model):
                            result = self._complete_ollama(self.workhorse_model, prompt, system, temperature)
                        else:
                            raise RuntimeError(
                                f"API 调用失败且本地不可用：{exc}。请检查网络/Key，或启动 Ollama。"
                            ) from exc
                else:
                    raise RuntimeError(decision.reason or "无可用模型")

                # 3. 缓存结果
                self._cache.put(prompt, system, temperature, decision.model, result)

                # 4. 记录监控
                duration = time.monotonic() - start
                self._monitor.record(duration, decision.model, decision.provider, True)

                return result
            except Exception as exc:
                duration = time.monotonic() - start
                self._monitor.record(duration, decision.model, decision.provider, False)
                raise
        finally:
            self._guard.release(decision.model)

    def _complete_ollama(
        self, model: str, prompt: str, system: str, temperature: float,
    ) -> tuple[str, str]:
        resolved_model = self._resolve_local_model(model) or model
        raw = self._client(resolved_model).chat(
            prompt, system=system, temperature=temperature,
        )
        reasoning, clean = _split_think(raw)
        return clean, reasoning

    def _complete_deepseek(self, prompt: str, system: str, temperature: float) -> tuple[str, str]:
        from apex_config import get_config
        from apex_web.api.context import get_db
        from apex_deepseek import DeepSeekClient

        client = DeepSeekClient(config=get_config(), db=get_db())
        resp = client.chat_text(
            prompt, system=system, temperature=temperature, call_type="socratic",
        )
        text = (resp.content or "").strip()
        reasoning = getattr(resp, "reasoning_content", "") or ""
        # 兼容性处理：如果 API 响应内容里仍含有 <think> 标签，将其拆分
        if "<think>" in text:
            api_reasoning, api_clean = _split_think(text)
            if api_reasoning:
                reasoning = (reasoning + "\n" + api_reasoning).strip()
                text = api_clean
        if not text and reasoning:
            text = reasoning
        return text, reasoning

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

    def _client(self, model: str) -> OllamaClient:
        resolved = self._resolve_local_model(model) or model
        if resolved not in self._clients:
            self._clients[resolved] = OllamaClient(
                model=resolved,
                base_url=getattr(self.config, "ollama_base_url", "http://localhost:11434"),
                timeout=getattr(self.config, "ollama_timeout", 120),
            )
        return self._clients[resolved]

    # ---------- v5.2 新增：健康报告增强 ----------

    def health_report(self) -> dict[str, Any]:
        """供 settings API 返回前端的可用性报告（含缓存和负载信息）。"""
        alive = self._ollama_alive()
        models = self._installed_models() if alive else []
        has_key = bool(getattr(self.config, "deepseek_api_key", ""))
        workhorse = self.workhorse_model

        return {
            "ollama_available": alive,
            "ollama_models": models,
            "has_deepseek_key": has_key,
            "workhorse_model": workhorse,
            "workhorse_ready": workhorse in models,
            "reasoning_model": self.LOCAL_R1,
            "reasoning_ready": self.LOCAL_R1 in models,
            "prefer_local": bool(getattr(self.config, "prefer_local_model", True)),
            "routing": {
                "基础/中等(1-3)": self.decide(3, task_type="general").model or self.decide(3, task_type="general").reason,
                "压轴/竞赛(4-5)": self.decide(5, task_type="general").model or self.decide(5, task_type="general").reason,
            },
            # v5.2 新增：缓存统计
            "cache": self._cache.stats,
            # v5.2 新增：负载监控
            "load": {
                "overall": self._monitor.get_latency(),
                "ollama": self._monitor.get_latency(provider="ollama"),
                "api": self._monitor.get_latency(provider="api"),
            },
            "memory_note": (
                f"主力 {workhorse}≈4.7GB 常驻；"
                f"R1 推理模型≈4.7GB。"
                "16GB 同一时刻只驻留一个，切换有约 15-30s 重载。"
            ),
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
