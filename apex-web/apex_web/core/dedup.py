"""语义去重（v6.2 新增，审计 #37）。

文本比对（difflib）抓不住"换了排版/改了说法但考的是同一道题"；语义去重用
Text Embedding 余弦相似度补上这一层：

  归一化题干 → Ollama Embedding（nomic-embed-text，本地零成本）
             → 与题库向量比余弦相似度，>= 0.95 判重复

设计约束：
  * **纯可选增强**：Embedding 模型未安装 / Ollama 离线 → 静默降级 difflib
    模糊比对（0.9 阈值），导入功能永不因此不可用；
  * 向量落库缓存（question_embeddings 表，主库），一题只算一次；
  * 首次使用要给存量题库补向量，用**时间预算**兜底（默认 20s）——算不完的
    部分本次退化为 difflib，下次导入继续补，不会把上传请求拖超时。
"""

from __future__ import annotations

import array
import difflib
import re
import time
from typing import Any

import httpx

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.dedup")

EMBED_MODEL_DEFAULT = "embedding-3"   # 智谱 embedding-3（云端，OpenAI 兼容 /embeddings）
SIM_THRESHOLD = 0.95          # 余弦相似度判重阈值（审计建议值）
DIFFLIB_THRESHOLD = 0.90      # 降级路径的字符串相似度阈值
_BACKFILL_BUDGET_SECS = 20.0  # 单次导入为存量题补向量的时间预算
_EMBED_TIMEOUT = 10.0
_UNAVAILABLE_COOLDOWN = 600.0  # 探测到 embedding 不可用后的静默期（秒）

_CREATE_EMBED_TABLE = """
    CREATE TABLE IF NOT EXISTS question_embeddings (
        question_id INTEGER PRIMARY KEY,
        model TEXT NOT NULL,
        dim INTEGER NOT NULL,
        vec BLOB NOT NULL,
        updated_at REAL NOT NULL
    )
"""

# embedding 服务不可用时间戳（进程内熔断，避免每次导入都白探测）
_unavailable_until = 0.0


def _norm_for_match(text: str) -> str:
    """比对用归一化：去空白/标点/LaTeX 修饰符，保留字母数字与运算结构。"""
    s = (text or "").lower()
    s = re.sub(r"\\(?:d?frac|sqrt|left|right|cdot|times|,)", "", s)
    s = re.sub(r"[\s，。；：、,.;:$\\{}()（）\[\]「」【】]", "", s)
    return s[:400]


def _embed_model() -> str:
    try:
        import apex_config
        cfg = apex_config.get_config()
        return getattr(cfg, "embed_model", "") or EMBED_MODEL_DEFAULT
    except Exception:  # noqa: BLE001
        return EMBED_MODEL_DEFAULT


def _embed_credentials() -> tuple[str, str] | None:
    """返回 embedding 供应商的 (api_key, base_url)。

    v7.0 云端：走 AI 路由的供应商凭据（默认智谱，embed_provider 可覆盖）。
    未配置 Key 返回 None → 调用方降级 difflib。
    """
    try:
        from apex_web.core.cockpit import get_airouter
        import apex_config
        router = get_airouter()
        cfg = apex_config.get_config()
        provider = (getattr(cfg, "embed_provider", "") or "").strip() or router.api_provider
        key = router._provider_key(provider)          # noqa: SLF001
        base = router._provider_base_url(provider)     # noqa: SLF001
        if key and base:
            return key, base.rstrip("/")
    except Exception:  # noqa: BLE001
        pass
    return None


def embed_text(text: str) -> list[float] | None:
    """单条文本向量化（云端 /embeddings）。不可用返回 None 并进入静默期。"""
    global _unavailable_until
    if time.monotonic() < _unavailable_until:
        return None
    creds = _embed_credentials()
    if creds is None:
        _unavailable_until = time.monotonic() + _UNAVAILABLE_COOLDOWN
        return None
    key, base = creds
    try:
        with httpx.Client(timeout=_EMBED_TIMEOUT, trust_env=False) as client:
            resp = client.post(
                f"{base}/embeddings",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"model": _embed_model(), "input": _norm_for_match(text) or text[:400]},
            )
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        data = (resp.json().get("data") or [{}])[0]
        vec = data.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise RuntimeError("响应缺 embedding 字段")
        return [float(x) for x in vec]
    except Exception as exc:  # noqa: BLE001
        _logger.info("Embedding 不可用（%s），%d 秒内降级 difflib 比对",
                     exc, int(_UNAVAILABLE_COOLDOWN))
        _unavailable_until = time.monotonic() + _UNAVAILABLE_COOLDOWN
        return None


def _cos(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _vec_to_blob(vec: list[float]) -> bytes:
    return array.array("f", vec).tobytes()


def _blob_to_vec(blob: bytes) -> list[float]:
    a = array.array("f")
    a.frombytes(blob)
    return list(a)


def _cached_embeddings(db: Database, model: str) -> dict[int, list[float]]:
    db.execute(_CREATE_EMBED_TABLE)
    rows = db.query_all(
        "SELECT question_id, vec FROM question_embeddings WHERE model = ?", (model,)
    )
    return {int(r["question_id"]): _blob_to_vec(r["vec"]) for r in rows}


def _backfill_embeddings(db: Database, model: str, cache: dict[int, list[float]],
                         deadline: float) -> None:
    """给缺向量的存量题补算，直到超出时间预算。"""
    rows = db.query_all("SELECT id, content FROM questions ORDER BY id DESC LIMIT 3000")
    missing = [r for r in rows if int(r["id"]) not in cache]
    done = 0
    for r in missing:
        if time.monotonic() > deadline:
            _logger.info("Embedding 补算达到时间预算，剩余 %d 题下次继续", len(missing) - done)
            break
        vec = embed_text(str(r["content"] or ""))
        if vec is None:
            return  # 服务掉线，直接放弃本轮
        db.execute(
            "INSERT INTO question_embeddings (question_id, model, dim, vec, updated_at) "
            "VALUES (?,?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET "
            "model=excluded.model, dim=excluded.dim, vec=excluded.vec, updated_at=excluded.updated_at",
            (int(r["id"]), model, len(vec), _vec_to_blob(vec), time.time()),
        )
        cache[int(r["id"])] = vec
        done += 1


def store_embedding(db: Database, question_id: int, content: str) -> None:
    """新题入库后写入向量缓存（失败静默——只是下次导入多算一遍）。"""
    vec = embed_text(content)
    if vec is None:
        return
    try:
        db.execute(_CREATE_EMBED_TABLE)
        db.execute(
            "INSERT INTO question_embeddings (question_id, model, dim, vec, updated_at) "
            "VALUES (?,?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET "
            "model=excluded.model, dim=excluded.dim, vec=excluded.vec, updated_at=excluded.updated_at",
            (question_id, _embed_model(), len(vec), _vec_to_blob(vec), time.time()),
        )
    except Exception:  # noqa: BLE001
        pass


class SemanticDeduper:
    """一次导入会话的查重器：加载/补算题库向量一次，逐条判重。"""

    def __init__(self, db: Database, *, budget_secs: float = _BACKFILL_BUDGET_SECS) -> None:
        self._db = db
        self._model = _embed_model()
        self._existing_texts: list[str] = []
        self._existing_norms: set[str] = set()
        self._vectors: list[list[float]] = []
        self._semantic_ready = False

        rows = db.query_all("SELECT id, content FROM questions ORDER BY id DESC LIMIT 3000")
        by_id: dict[int, str] = {int(r["id"]): str(r["content"] or "") for r in rows}
        self._existing_texts = list(by_id.values())
        self._existing_norms = {_norm_for_match(t) for t in self._existing_texts}

        # 语义层：探测 + 补算（受时间预算约束）
        probe = embed_text("探测")
        if probe is not None:
            cache = _cached_embeddings(db, self._model)
            _backfill_embeddings(db, self._model, cache,
                                 deadline=time.monotonic() + budget_secs)
            self._vectors = [cache[qid] for qid in by_id if qid in cache]
            self._semantic_ready = bool(self._vectors)

    @property
    def semantic_ready(self) -> bool:
        return self._semantic_ready

    def is_duplicate(self, content: str) -> tuple[bool, str]:
        """判重。返回 (是否重复, 判定依据)。"""
        norm = _norm_for_match(content)
        if norm and norm in self._existing_norms:
            return True, "题干完全一致"
        if self._semantic_ready:
            vec = embed_text(content)
            if vec is not None:
                best = max((_cos(vec, v) for v in self._vectors), default=0.0)
                if best >= SIM_THRESHOLD:
                    return True, f"语义相似度 {best:.3f} ≥ {SIM_THRESHOLD}"
                return False, ""
        # 降级：difflib 模糊比对（限同量级长度的候选，控制耗时）
        for old in self._existing_texts:
            if abs(len(old) - len(content)) > max(40, len(content) // 2):
                continue
            if difflib.SequenceMatcher(None, _norm_for_match(old), norm).ratio() >= DIFFLIB_THRESHOLD:
                return True, "文本相似度 ≥ 0.9"
        return False, ""

    def register(self, content: str, question_id: int | None = None) -> None:
        """新入库的题加入比对集（同批次内部也要互查）。"""
        self._existing_norms.add(_norm_for_match(content))
        self._existing_texts.append(content)
        if question_id is not None and self._semantic_ready:
            vec = embed_text(content)
            if vec is not None:
                self._vectors.append(vec)
                try:
                    self._db.execute(
                        "INSERT INTO question_embeddings (question_id, model, dim, vec, updated_at) "
                        "VALUES (?,?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET "
                        "model=excluded.model, dim=excluded.dim, vec=excluded.vec, "
                        "updated_at=excluded.updated_at",
                        (question_id, self._model, len(vec), _vec_to_blob(vec), time.time()),
                    )
                except Exception:  # noqa: BLE001
                    pass


# ── 存量题库查重（管理端）──────────────────────────────────────────
#
# 与导入时的 SemanticDeduper 不同：那个是"新题该不该入库"的一次性判断，
# 这里是"库里已经有哪些重复"的全量扫描，供管理员复核与清理。
#
# 判据为什么不能只看文本相似度
# ----------------------------
# 实测本题库：179「求证 f(x₂) > (1-2√e)/e」与 209「求证 f(x₂) > -3/2」
# 文本相似度 0.94——题干、条件、措辞几乎逐字相同，**要证的结论却不是一回事**，
# 是两道独立的题。而 182 与 200 相似度 1.000、差别只是「，求证」与「。求证」，
# 才是真重复。纯文本相似度分不出"差个标点"和"差个结论"。
#
# 所以把数学表达式单独抽出来比：$...$ 里的内容去掉空白与花括号后逐字符比对。
# 数学式一字不差 + 文本归一后相同 → 确定重复，可安全删除；
# 文本高度相似但数学式有差异 → 疑似，一律交人工判断，**绝不自动删**。

_DUP_NEAR_RATIO = 0.90       # 疑似重复的文本相似度下限
_MATH_RE = re.compile(r"\$([^$]+)\$")


def _math_signature(text: str) -> str:
    """题面里全部数学表达式的归一化签名（去空白/花括号/反斜杠）。"""
    return re.sub(r"[\s{}\\]", "", "".join(_MATH_RE.findall(text or "")))


def _keep_priority(row: dict[str, Any]) -> tuple:
    """同组里留哪一道：有解析 > 有分类 > 质量分高 > id 小（先入库的）。"""
    return (
        1 if str(row.get("answer") or "").strip() else 0,
        1 if str(row.get("category") or "").strip() else 0,
        float(row.get("quality_score") or 0),
        -int(row.get("id") or 0),
    )


def scan_duplicates(db: Database, *, limit: int = 5000) -> dict[str, Any]:
    """全量扫描题库重复项，分「确定」与「疑似」两档返回。

    确定档（``certain``）：归一化文本相同 **且** 数学式签名相同——可安全清理。
    疑似档（``suspect``）：文本相似度 ≥ :data:`_DUP_NEAR_RATIO` 但数学式不同，
    只列出供人工判断；变式题、同源不同结论的题都会落在这一档，自动删会丢内容。
    """
    import difflib

    rows = db.query_all(
        "SELECT id, content, answer, category, quality_score FROM questions "
        f"ORDER BY id LIMIT {int(limit)}"
    )
    items = [dict(r) for r in rows]
    for it in items:
        it["_norm"] = _norm_for_match(it["content"] or "")
        it["_math"] = _math_signature(it["content"] or "")

    # ── 确定档：按 (归一文本, 数学签名) 分桶 ──
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for it in items:
        if len(it["_norm"]) < 12:          # 过短题面不参与，避免误伤
            continue
        buckets.setdefault((it["_norm"], it["_math"]), []).append(it)

    certain: list[dict[str, Any]] = []
    dropped: set[int] = set()
    for group in buckets.values():
        if len(group) < 2:
            continue
        group.sort(key=_keep_priority, reverse=True)
        keep, drop = group[0], group[1:]
        certain.append({
            "keep": int(keep["id"]),
            "drop": [int(d["id"]) for d in drop],
            "content": (keep["content"] or "")[:160],
        })
        dropped.update(int(d["id"]) for d in drop)

    # ── 疑似档：确定档已处理的不再参与 ──
    pool = [it for it in items if int(it["id"]) not in dropped and len(it["_norm"]) >= 20]
    suspect: list[dict[str, Any]] = []
    paired: set[int] = set()
    for i, a in enumerate(pool):
        if int(a["id"]) in paired:
            continue
        for b in pool[i + 1:]:
            if int(b["id"]) in paired:
                continue
            if abs(len(a["_norm"]) - len(b["_norm"])) > len(a["_norm"]) * 0.3:
                continue
            if a["_norm"] == b["_norm"] and a["_math"] == b["_math"]:
                continue                    # 已在确定档
            ratio = difflib.SequenceMatcher(None, a["_norm"], b["_norm"]).ratio()
            if ratio < _DUP_NEAR_RATIO:
                continue
            paired.add(int(b["id"]))
            suspect.append({
                "a": int(a["id"]), "b": int(b["id"]),
                "similarity": round(ratio, 3),
                "same_math": a["_math"] == b["_math"],
                "content_a": (a["content"] or "")[:160],
                "content_b": (b["content"] or "")[:160],
            })
            break                            # 每题只配一对，避免链式爆炸

    certain.sort(key=lambda g: -len(g["drop"]))
    suspect.sort(key=lambda p: -p["similarity"])
    return {
        "scanned": len(items),
        "certain": certain,
        "suspect": suspect[:200],
        "certain_drop_count": len(dropped),
    }
