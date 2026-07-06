"""方法论提炼。

从题库中某一类题提炼解题方法论：常见题型、常用方法、一般步骤、常见陷阱、典型例题、
优化技巧。本地优先（数据驱动：题型分布来自 apex-math 分类、方法来自频率统计、陷阱
来自错误分布、例题取好题），有 client 时用 AI 补充更具体的步骤与技巧。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_deepseek import ChatMessage, DeepSeekClient, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger
from apex_math import classify
from apex_math.exceptions import MathError

from .methods import method_frequency
from .models import Methodology, MethodUsage

_logger = get_logger("apex.methodology")

_GENERIC_STEPS = [
    "审题：明确已知条件与所求目标",
    "定型：判断题型，选择合适的方法",
    "求解：按方法分步推导，关注定义域与前提",
    "检验：回代验证，检查范围与特例",
]
_GENERIC_TIPS = [
    "优先选用高频且稳健的方法，减少计算量",
    "先特殊后一般，先定性后定量",
    "一题多解时对比择优，培养方法选择能力",
]


def _problem_types(db: Database, questions: list, *, top: int = 4) -> list[str]:
    """统计这批题的题型分布（apex-math 分类），取最常见的若干种。"""
    counts: dict[str, int] = {}
    for q in questions:
        try:
            ptype = classify(q.content).problem_type.value
        except (MathError, Exception):  # noqa: BLE001 - 分类失败不阻断
            continue
        if ptype and ptype != "未知":
            counts[ptype] = counts.get(ptype, 0) + 1
    return [t for t, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:top]]


def _pitfalls(db: Database, question_ids: list[int]) -> list[str]:
    """从这批题的作答错误类型中提炼常见陷阱。"""
    if not question_ids:
        return ["忽略定义域与前提条件", "含参时分类讨论不全"]
    placeholders = ",".join("?" * len(question_ids))
    rows = db.query_all(
        f"SELECT mistake_type, COUNT(*) AS n FROM attempts "
        f"WHERE mistake_type IS NOT NULL AND question_id IN ({placeholders}) "
        f"GROUP BY mistake_type ORDER BY n DESC",
        tuple(question_ids),
    )
    pitfalls = [f"易犯「{r['mistake_type']}」（已出现 {r['n']} 次）" for r in rows[:3]]
    return pitfalls or ["忽略定义域与前提条件", "含参时分类讨论不全"]


def _example_ids(db: Database, category: str | None, questions: list, *, top: int = 3) -> list[int]:
    """挑选典型例题：优先好题，其次高质量分。"""
    ranked = sorted(
        (q for q in questions if q.id is not None),
        key=lambda q: (q.is_premium, q.quality_score),
        reverse=True,
    )
    return [q.id for q in ranked[:top]]


def extract_methodology(
    db: Database, category: str | None = None, *, client: DeepSeekClient | None = None
) -> Methodology:
    """提炼某类题的解题方法论。

    Args:
        db: 数据库。
        category: 一级分类；None 表示全库。
        client: 可选 DeepSeek 客户端（补充更具体的步骤/陷阱/技巧）。

    Returns:
        :class:`Methodology`。

    Examples:
        >>> # m = extract_methodology(db, "函数")
        >>> # m.methods[0].name  # 最高频方法
    """
    if category:
        questions = questions_crud.list_by_category(db, category)
    else:
        rows = db.query_all("SELECT id FROM questions ORDER BY id")
        questions = [questions_crud.get(db, int(r["id"])) for r in rows]
        questions = [q for q in questions if q is not None]

    methods: list[MethodUsage] = method_frequency(db, category=category)
    problem_types = _problem_types(db, questions)
    question_ids = [q.id for q in questions if q.id is not None]
    examples = _example_ids(db, category, questions)

    methodology = Methodology(
        category=category or "全部",
        problem_types=problem_types,
        methods=methods[:8],
        general_steps=list(_GENERIC_STEPS),
        pitfalls=_pitfalls(db, question_ids),
        example_question_ids=examples,
        optimization_tips=list(_GENERIC_TIPS),
        source="local",
    )

    if client is not None:
        try:
            _enrich_with_ai(client, methodology, questions)
        except DeepSeekError as exc:
            _logger.warning("AI 方法论提炼失败，保留本地结果：%s", exc)
    return methodology


_AI_PROMPT = """你是资深高中数学教研员，请为「{category}」这类题提炼解题方法论。

【常见题型】{types}
【题库高频方法】{methods}
【典型题面示例】{samples}

请只输出 JSON（数组均为字符串）：
{{"general_steps": [str], "pitfalls": [str], "optimization_tips": [str]}}
分别是：通用解题步骤、常见陷阱、优化技巧。"""


def _enrich_with_ai(client: DeepSeekClient, methodology: Methodology, questions: list) -> None:
    samples = "；".join(q.content[:40] for q in questions[:3]) or "（无）"
    data: dict[str, Any] = client.chat_structured(
        [ChatMessage(Role.USER, _AI_PROMPT.format(
            category=methodology.category,
            types="、".join(methodology.problem_types) or "（未知）",
            methods="、".join(m.name for m in methodology.methods) or "（无）",
            samples=samples))],
        required_keys=["general_steps"],
        call_type="deep_summary",
    )
    steps = [str(s) for s in data.get("general_steps", []) if str(s).strip()]
    pitfalls = [str(s) for s in data.get("pitfalls", []) if str(s).strip()]
    tips = [str(s) for s in data.get("optimization_tips", []) if str(s).strip()]
    if steps:
        methodology.general_steps = steps
    if pitfalls:
        methodology.pitfalls = pitfalls
    if tips:
        methodology.optimization_tips = tips
    methodology.source = "ai"
