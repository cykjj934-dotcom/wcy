"""分步解析引擎 — 调用 AI 为题目生成逐步解析，标注每一步依据的定理/公理。

风格参考 Photomath / Wolfram Alpha：每步包含操作、结果、依据。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database


def generate_step_by_step(
    db: Database,
    question_id: int,
    force_regenerate: bool = False,
) -> list[dict[str, Any]]:
    """为指定题目生成分步解析。

    返回列表，每项:
        {step: int, action: str, result: str, axiom: str}

    优先从数据库 solutions 表取已缓存的解析；无缓存时调用 LLM 生成。
    """
    # 1. 读题
    from apex_db.crud import questions as qcrud
    q = qcrud.get(db, question_id)
    if q is None:
        return _fallback_steps("题目不存在")

    # 2. 优先取缓存的解析
    if not force_regenerate:
        cached = _cached_steps(db, question_id)
        if cached:
            return cached

    # 3. 调用 AI 生成
    content = q.content or ""
    answer = q.answer or ""
    category = q.category or ""
    diff = q.difficulty or 0.5

    from apex_logger import get_logger
    _logger = get_logger(__name__)

    try:
        steps = _ai_generate_steps(content, answer, category, diff)
        if steps:
            _cache_steps(db, question_id, steps)
            return steps
    except RuntimeError as e:
        _logger.warning("AI 分步解析不可用（%s），降级为启发式模板", e)
    except Exception as e:
        _logger.error("AI 分步解析异常: %s", e)

    _logger.info("使用启发式模板生成分步解析（qid=%d）", question_id)
    return _heuristic_steps(content, answer, category)


# ── 缓存层 ────────────────────────────────────────────────────────


def _cached_steps(db: Database, question_id: int) -> list[dict[str, Any]] | None:
    """从 solutions 表中读取已缓存的分布解析。"""
    import json

    rows = db.query_all(
        "SELECT key_steps FROM solutions WHERE question_id = ? AND method_type = 'step-by-step' "
        "ORDER BY id ASC LIMIT 1",
        (question_id,),
    )
    if not rows:
        return None
    try:
        return json.loads(rows[0]["key_steps"])
    except (json.JSONDecodeError, TypeError):
        return None


def _cache_steps(db: Database, question_id: int, steps: list[dict[str, Any]]) -> None:
    """缓存分步解析到 solutions 表。"""
    import json
    now = __import__("datetime").datetime.now().isoformat()

    # apex-db 连接为自动提交模式；此前误调不存在的 db.commit() 抛 AttributeError
    # 被上层静默吞掉，导致分步解析缓存从未真正写入过。
    db.execute(
        "INSERT INTO solutions (question_id, method_name, method_type, key_steps, created_at) "
        "VALUES (?, ?, 'step-by-step', ?, ?)",
        (question_id, "分步解析", json.dumps(steps, ensure_ascii=False), now),
    )


# ── AI 生成 ────────────────────────────────────────────────────────


def _ai_generate_steps(
    content: str,
    answer: str,
    category: str,
    difficulty: float,
) -> list[dict[str, Any]] | None:
    """调用 Cockpit LLM 生成分步解析。"""
    from apex_web.core.cockpit import get_airouter

    router = get_airouter()
    diff_level = max(1, min(5, round(difficulty * 5)))
    prompt = f"""请为下面这道数学题生成分步解析。每步包含：操作（做了什么）、结果（得到的中间结果）、依据（引用的定理/公理/公式）。

题目：{content}

参考答案：{answer}

知识点领域：{category}

请严格按照以下 JSON 格式输出（不要包含其他内容）：

[
  {{"step": 1, "action": "操作描述", "result": "中间结果", "axiom": "依据的定理或公理"}},
  ...
]

要求：
1. 每一步只做一件事
2. axiom 必须具体到定理名称（如「正弦定理」「均值不等式」「换元法」），不能笼统写「已知」
3. 步骤数控制在 3-8 步之间
4. 最后一步的 result 应对齐参考答案"""

    try:
        result = router.free_chat(diff_level, prompt, task_type="enrich")
        reply = result.get("reply", "")
        return _parse_json_steps(reply)
    except RuntimeError:
        return None


def _parse_json_steps(reply: str) -> list[dict[str, Any]] | None:
    """从 AI 回复中提取 JSON 步骤数组。

    增加结构校验：每步必须包含 action/result/axiom，且 step 为正整数。
    """
    import json
    import re

    # 尝试找 JSON 数组
    match = re.search(r'\[[\s\S]*\]', reply)
    if not match:
        return None
    try:
        steps = json.loads(match.group(0))
        result = []
        for i, s in enumerate(steps):
            if not isinstance(s, dict):
                continue
            # 校验必需字段
            action = str(s.get("action", "")).strip()
            result_text = str(s.get("result", "")).strip()
            axiom = str(s.get("axiom", "")).strip()
            if not action or not result_text or not axiom:
                continue  # 跳过缺少关键信息的步骤
            result.append({
                "step": int(s.get("step", i + 1)),
                "action": action,
                "result": result_text,
                "axiom": axiom,
            })
        return result if result else None
    except (json.JSONDecodeError, Exception):
        return None


# ── 启发式回退（无 AI 时，基于题型生成模板） ─────────────────────


_KNOWN_PROOFS: dict[str, list[dict[str, Any]]] = {
    "均值不等式": [
        {"step": 1, "action": "写出已知条件", "result": "设 a,b > 0", "axiom": "题设"},
        {"step": 2, "action": "应用均值不等式", "result": "(a+b)/2 ≥ √(ab)", "axiom": "均值不等式（AM-GM）"},
        {"step": 3, "action": "等号成立条件", "result": "当 a=b 时取等", "axiom": "均值不等式取等条件"},
    ],
    "韦达定理": [
        {"step": 1, "action": "设方程 ax²+bx+c=0 的两根为 x₁,x₂", "result": "ax²+bx+c=0", "axiom": "一元二次方程标准形式"},
        {"step": 2, "action": "应用韦达定理", "result": "x₁+x₂=-b/a, x₁x₂=c/a", "axiom": "韦达定理"},
        {"step": 3, "action": "代入具体系数", "result": "代入求解目标表达式", "axiom": "代数运算"},
    ],
    "正弦定理": [
        {"step": 1, "action": "标注三角形 ABC 各边与角", "result": "a/sinA = b/sinB = c/sinC", "axiom": "正弦定理"},
        {"step": 2, "action": "代入已知量求解", "result": "得出目标边长或角度", "axiom": "方程求解"},
    ],
    "余弦定理": [
        {"step": 1, "action": "写出余弦定理表达式", "result": "c²=a²+b²-2ab·cosC", "axiom": "余弦定理"},
        {"step": 2, "action": "代入已知量", "result": "计算得到 c", "axiom": "代数运算"},
    ],
    "对数运算": [
        {"step": 1, "action": "应用对数性质合并项", "result": "logₐ(MN)=logₐM+logₐN", "axiom": "对数乘法性质"},
        {"step": 2, "action": "化简得最终结果", "result": "x = ...", "axiom": "对数定义"},
    ],
    "三角函数化简": [
        {"step": 1, "action": "应用三角恒等式", "result": "sin²θ+cos²θ=1", "axiom": "平方恒等式"},
        {"step": 2, "action": "化简表达式", "result": "化简为标准形式", "axiom": "代数化简"},
    ],
    "导数应用": [
        {"step": 1, "action": "对函数求导", "result": "f'(x) = ...", "axiom": "求导法则（幂/链式法则）"},
        {"step": 2, "action": "令 f'(x)=0 求驻点", "result": "x₀ = ...", "axiom": "极值必要条件"},
        {"step": 3, "action": "判断极值类型", "result": "极大/极小", "axiom": "二阶导数判别法或单调性"},
    ],
    "概率计算": [
        {"step": 1, "action": "确定样本空间", "result": "n(Ω) = ...", "axiom": "古典概型样本空间"},
        {"step": 2, "action": "确定事件 A 的有利结果数", "result": "n(A) = ...", "axiom": "计数原理"},
        {"step": 3, "action": "计算概率", "result": "P(A)=n(A)/n(Ω) = ...", "axiom": "古典概率公式"},
    ],
    "数列求和": [
        {"step": 1, "action": "判断数列类型", "result": "等差数列/等比数列/可求和数列", "axiom": "数列分类"},
        {"step": 2, "action": "写出通项公式", "result": "aₙ = ...", "axiom": "数列通项"},
        {"step": 3, "action": "应用求和公式", "result": "Sₙ = ...", "axiom": "等差数列/等比数列求和公式"},
    ],
}


_HEURISTIC_KEYWORDS = {
    "均值": "均值不等式",
    "韦达": "韦达定理",
    "正弦": "正弦定理",
    "余弦": "余弦定理",
    "对数|log": "对数运算",
    "sin|cos|tan|三角": "三角函数化简",
    "导数|f'|极值|单调|切线": "导数应用",
    "概率|随机|期望|分布": "概率计算",
    "数列|等差|等比|求和|aₙ|Sₙ": "数列求和",
}


def _heuristic_steps(content: str, answer: str, category: str) -> list[dict[str, Any]]:
    """基于关键词匹配生成启发式步骤模板。"""
    import re

    for pattern, proof_key in _HEURISTIC_KEYWORDS.items():
        if re.search(pattern, content, re.IGNORECASE):
            template = list(_KNOWN_PROOFS.get(proof_key, []))
            if template and answer:
                template[-1] = dict(template[-1], result=answer)
            return template

    # 通用回退
    return [
        {"step": 1, "action": "审题，提取已知条件和求解目标", "result": "明确题设", "axiom": "审题分析"},
        {"step": 2, "action": "选择合适的数学工具/公式", "result": "建立方程/表达式", "axiom": f"所属领域：{category}"},
        {"step": 3, "action": "执行计算或推导", "result": "得出中间结果", "axiom": "代数/几何运算"},
        {"step": 4, "action": "化简得最终结果", "result": answer or "需要进一步计算", "axiom": "化简与检验"},
    ]


def _fallback_steps(reason: str) -> list[dict[str, Any]]:
    return [{"step": 0, "action": reason, "result": "—", "axiom": "—"}]
