"""题库治理：批量知识点标注 / 分类归一 / 难度 / 题型 / Rubric 生成（v7.0）。

面向存量题库治理（348 道题 87% 缺知识点、分类混乱、解答题无参考答案/评分细则）。
这是**运行时批处理**——真正刷库需消耗 API 额度，由管理员显式触发；本模块的
纯函数（normalize_category / parse_tag_result / rubric 校验）可离线单测。

流水线（每题）：
    题干 → LLM 结构化标注（知识点/难度/题型/分类）→ 分类归一到 12 大高考模块
    → 解答题再生成分步标准答案 + 评分细则 Rubric → 写回 questions / rubrics 表

对外：
    normalize_category(name) -> 12 模块之一 或 None
    tag_question(router, content, answer) -> TagResult
    generate_rubric(router, content, answer) -> Rubric（解答题）
    run_batch(db, router, ...) -> 批处理统计（dry_run 只算不写库）
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from apex_logger import get_logger

_logger = get_logger("apex.tagger")

# ── 12 大高考模块（强制分类归一标准）──────────────────────────────
CANONICAL_MODULES: tuple[str, ...] = (
    "集合与逻辑", "函数与导数", "三角函数", "数列", "不等式", "平面向量",
    "复数", "立体几何", "解析几何", "概率统计", "推理与证明", "算法与组合",
)

# 归一规则：题库脏分类名 → 规范模块（顺序敏感，先匹配更具体的关键词）
_NORMALIZE_RULES: list[tuple[str, str]] = [
    ("集合", "集合与逻辑"), ("逻辑", "集合与逻辑"), ("充分", "集合与逻辑"), ("命题", "集合与逻辑"),
    ("导数", "函数与导数"), ("函数", "函数与导数"), ("指数", "函数与导数"), ("对数", "函数与导数"),
    ("三角", "三角函数"), ("正弦", "三角函数"), ("余弦", "三角函数"), ("解三角形", "三角函数"),
    ("数列", "数列"), ("等差", "数列"), ("等比", "数列"),
    ("不等式", "不等式"), ("基本不等式", "不等式"), ("线性规划", "不等式"),
    ("复数", "复数"),
    # 立体几何在"向量"之前——"立体几何与空间向量"这类混合名归到立体几何
    ("立体", "立体几何"), ("空间向量", "立体几何"), ("三视图", "立体几何"), ("棱锥", "立体几何"),
    ("棱柱", "立体几何"), ("棱台", "立体几何"), ("二面角", "立体几何"),
    ("向量", "平面向量"),
    ("解析", "解析几何"), ("圆锥曲线", "解析几何"), ("椭圆", "解析几何"),
    ("双曲线", "解析几何"), ("抛物线", "解析几何"), ("直线与圆", "解析几何"),
    ("概率", "概率统计"), ("统计", "概率统计"), ("分布", "概率统计"), ("期望", "概率统计"),
    ("证明", "推理与证明"), ("归纳", "推理与证明"), ("反证", "推理与证明"),
    ("算法", "算法与组合"), ("排列", "算法与组合"), ("组合", "算法与组合"), ("计数", "算法与组合"),
]


def normalize_category(name: str) -> str | None:
    """脏分类名归一到 12 大高考模块；无法归类返回 None。"""
    s = (name or "").strip()
    if not s:
        return None
    if s in CANONICAL_MODULES:
        return s
    for kw, module in _NORMALIZE_RULES:
        if kw in s:
            return module
    return None


@dataclass
class TagResult:
    category: str | None = None
    sub_category: str = ""
    knowledge_points: list[str] = field(default_factory=list)
    difficulty: float = 0.5
    question_type: str = "fill"


_TAG_SYSTEM = (
    "你是高考数学教研专家。给定一道题，输出严格 JSON（不要多余文字），字段：\n"
    '{"category":"12 大模块之一","sub_category":"更细的知识点名","knowledge_points":'
    '["考点1","考点2"],"difficulty":0.0到1.0,"question_type":'
    '"fill|single_choice|multi_choice|solution"}\n'
    f"category 必须是这 12 个之一：{'、'.join(CANONICAL_MODULES)}。"
)


def parse_tag_result(reply: str) -> TagResult | None:
    """解析 LLM 标注 JSON → TagResult（容错：抓首个 {...} 块）。"""
    m = re.search(r"\{[\s\S]*\}", reply or "")
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except (json.JSONDecodeError, TypeError):
        return None
    cat = normalize_category(str(d.get("category") or "")) or None
    qtype = str(d.get("question_type") or "fill").strip()
    if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
        qtype = "fill"
    try:
        diff = min(1.0, max(0.0, float(d.get("difficulty", 0.5))))
    except (TypeError, ValueError):
        diff = 0.5
    kps = [str(k).strip() for k in (d.get("knowledge_points") or []) if str(k).strip()]
    return TagResult(category=cat, sub_category=str(d.get("sub_category") or "").strip(),
                     knowledge_points=kps[:6], difficulty=diff, question_type=qtype)


def tag_question(router: Any, content: str, answer: str = "") -> TagResult | None:
    """调用 LLM 为单题打标签（走 fast 槽——高频低价）。router 需有 decide/_complete。"""
    try:
        decision = router.decide(3, task_type="doc")   # doc → fast 槽
        if not decision.usable:
            return None
        prompt = f"题目：{content}\n" + (f"答案：{answer}\n" if answer else "")
        reply, _ = router._complete(  # noqa: SLF001
            decision, prompt, system=_TAG_SYSTEM, temperature=0.1, use_cache=False)
        return parse_tag_result(reply)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("标注调用失败：%s", exc)
        return None


# ── Rubric（解答题分步评分细则）────────────────────────────────────
@dataclass
class RubricStep:
    id: int
    desc: str
    score: float
    check: str


@dataclass
class Rubric:
    total_score: float
    steps: list[RubricStep]

    def to_json(self) -> str:
        return json.dumps({
            "total_score": self.total_score,
            "steps": [{"id": s.id, "desc": s.desc, "score": s.score, "check": s.check}
                      for s in self.steps],
        }, ensure_ascii=False)


_RUBRIC_SYSTEM = (
    "你是高考数学阅卷组长。给定解答题与参考答案，输出该题的分步评分细则 Rubric，"
    "严格 JSON：{\"total_score\":12,\"steps\":[{\"id\":1,\"desc\":\"步骤描述\","
    "\"score\":2,\"check\":\"该步得分的判定要点\"}]}。步骤按高考评分标准拆分，"
    "每步分值之和等于 total_score。不要多余文字。"
)


def parse_rubric(reply: str) -> Rubric | None:
    m = re.search(r"\{[\s\S]*\}", reply or "")
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except (json.JSONDecodeError, TypeError):
        return None
    raw_steps = d.get("steps") or []
    steps: list[RubricStep] = []
    for i, s in enumerate(raw_steps, 1):
        if not isinstance(s, dict):
            continue
        try:
            score = float(s.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        desc = str(s.get("desc") or "").strip()
        if desc and score > 0:
            steps.append(RubricStep(id=int(s.get("id", i)), desc=desc, score=score,
                                    check=str(s.get("check") or "").strip()))
    if not steps:
        return None
    try:
        total = float(d.get("total_score") or sum(s.score for s in steps))
    except (TypeError, ValueError):
        total = sum(s.score for s in steps)
    return Rubric(total_score=total, steps=steps)


def generate_rubric(router: Any, content: str, answer: str) -> Rubric | None:
    """为解答题生成 Rubric（走 strong 槽——评分细则质量敏感）。"""
    try:
        decision = router.decide(4, task_type="generate")   # strong 槽
        if not decision.usable:
            return None
        prompt = f"题目：{content}\n参考答案：{answer or '（无，请你先解出标准答案再拆分）'}"
        reply, _ = router._complete(  # noqa: SLF001
            decision, prompt, system=_RUBRIC_SYSTEM, temperature=0.2, use_cache=False)
        return parse_rubric(reply)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("Rubric 生成失败：%s", exc)
        return None


_CREATE_RUBRICS = """
    CREATE TABLE IF NOT EXISTS rubrics (
        question_id INTEGER PRIMARY KEY,
        total_score REAL NOT NULL,
        steps_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
"""


def run_batch(db: Any, router: Any, *, limit: int = 500, only_missing: bool = True,
              do_rubric: bool = True, dry_run: bool = False,
              progress: Callable[[int, int], None] | None = None) -> dict[str, Any]:
    """批量治理题库。dry_run=True 只统计不写库。

    only_missing：仅处理缺知识点/分类混乱的题（增量治理，省额度）。
    """
    where = ""
    if only_missing:
        where = ("WHERE category IS NULL OR category = '' "
                 "OR category NOT IN ({})".format(",".join("?" * len(CANONICAL_MODULES))))
    params = list(CANONICAL_MODULES) if only_missing else []
    rows = db.query_all(
        f"SELECT id, content, answer, question_type FROM questions {where} "
        f"ORDER BY id LIMIT ?", (*params, limit))

    if not dry_run:
        db.execute(_CREATE_RUBRICS)
    import datetime
    now = datetime.datetime.now().isoformat(timespec="seconds")
    stats = {"total": len(rows), "tagged": 0, "rubrics": 0, "skipped": 0}
    for i, r in enumerate(rows):
        tag = tag_question(router, r["content"], r.get("answer") or "")
        if tag is None or not tag.category:
            stats["skipped"] += 1
        else:
            stats["tagged"] += 1
            if not dry_run:
                db.execute(
                    "UPDATE questions SET category = ?, sub_category = ?, "
                    "difficulty = ?, question_type = ? WHERE id = ?",
                    (tag.category, tag.sub_category, tag.difficulty, tag.question_type, r["id"]))
            if do_rubric and (tag.question_type == "solution" or r.get("question_type") == "solution"):
                rub = generate_rubric(router, r["content"], r.get("answer") or "")
                if rub is not None:
                    stats["rubrics"] += 1
                    if not dry_run:
                        db.execute(
                            "INSERT INTO rubrics (question_id, total_score, steps_json, created_at) "
                            "VALUES (?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET "
                            "total_score=excluded.total_score, steps_json=excluded.steps_json",
                            (r["id"], rub.total_score, rub.to_json(), now))
        if progress:
            progress(i + 1, len(rows))
    return stats
