"""知识模块先修链（人教 A 版 2019 课程顺序，category 级轻量 DAG）。

对标 Khan Academy 的技能树思路：学生看到"函数 → 导数 → 极值"这样的先修关系，
薄弱模块直接给出"该先补哪里"。纯静态课程结构 + 真实做题正确率，无 AI 估算。

题库 category 命名不统一（"立体几何与空间向量模块" vs "立体几何"），
canonical_module 做关键词归一，与 core/practice._category_core 同思路。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_graph import knowledge_masteries, mastery_label

from .util import safe_call

# 规范模块（key, 显示名, 教材阶段）——按人教 A 2019 学习顺序
MODULES: list[dict[str, str]] = [
    {"key": "logic", "name": "集合与常用逻辑用语", "stage": "必修一"},
    {"key": "inequality", "name": "不等式", "stage": "必修一"},
    {"key": "function", "name": "函数与导数", "stage": "必修一 · 选必二"},
    {"key": "trig", "name": "三角函数", "stage": "必修一"},
    {"key": "vector", "name": "平面向量", "stage": "必修二"},
    {"key": "complex", "name": "复数", "stage": "必修二"},
    {"key": "solid", "name": "立体几何", "stage": "必修二 · 选必一"},
    {"key": "analytic", "name": "平面解析几何", "stage": "选必一"},
    {"key": "sequence", "name": "数列", "stage": "选必二"},
    {"key": "prob", "name": "概率统计", "stage": "必修二 · 选必三"},
]

# 先修边：(前置 → 后继)。控制在"错了该回头补谁"这个粒度，不追求学术完备。
EDGES: list[tuple[str, str]] = [
    ("logic", "inequality"),
    ("logic", "function"),
    ("inequality", "function"),
    ("inequality", "sequence"),
    ("function", "trig"),
    ("function", "sequence"),
    ("function", "analytic"),
    ("trig", "vector"),
    ("trig", "analytic"),
    ("vector", "solid"),
    ("vector", "analytic"),
    ("function", "prob"),
]

_NAME_BY_KEY = {m["key"]: m["name"] for m in MODULES}

# 新高考卷各模块分值占比的粗口径（0-1 相对权重，非精确分数）。
# 用于"薄弱模块"排序：同样 60% 正确率，圆锥曲线（大题 + 客观多点）显然
# 比复数（一道 5 分小题）更值得先补（审计 #33）。
GAOKAO_SCORE_WEIGHT: dict[str, float] = {
    "function": 0.95,   # 函数与导数：客观题多点开花 + 常年压轴
    "analytic": 0.90,   # 解析几何：圆锥曲线大题 + 客观题
    "solid": 0.80,      # 立体几何：大题 + 客观题
    "trig": 0.80,       # 三角：解答题第一题常客 + 客观题
    "prob": 0.80,       # 概率统计：大题 + 客观题
    "sequence": 0.70,   # 数列：大题轮换位 + 客观题
    "inequality": 0.55,
    "vector": 0.50,
    "complex": 0.35,    # 一道 5 分小题
    "logic": 0.35,
}


def gaokao_weight(category: str) -> float | None:
    """题库分类名 → 高考分值权重；无法归类返回 None（调用方给默认值）。"""
    key = canonical_module(category)
    return GAOKAO_SCORE_WEIGHT.get(key) if key else None


def canonical_module(category: str) -> str | None:
    """把题库分类名归一到规范模块 key；无法归类返回 None。"""
    s = (category or "").strip()
    if not s:
        return None
    # 顺序敏感：先匹配更具体的关键词
    rules: list[tuple[str, str]] = [
        ("立体", "solid"), ("空间向量", "solid"),
        ("解析", "analytic"), ("圆锥", "analytic"), ("直线与圆", "analytic"),
        ("数列", "sequence"),
        ("三角", "trig"),
        ("导数", "function"), ("函数", "function"),
        ("不等式", "inequality"),
        ("平面向量", "vector"), ("向量", "vector"),
        ("复数", "complex"),
        ("概率", "prob"), ("统计", "prob"), ("计数", "prob"),
        ("集合", "logic"), ("逻辑", "logic"), ("基础工具", "logic"),
    ]
    for kw, key in rules:
        if kw in s:
            return key
    return None


def prerequisite_map(db: Database) -> dict[str, Any]:
    """先修链 + 每模块掌握度 + 补救建议。

    掌握度口径与知识图谱（apex-graph）统一：模块 = 其下知识点掌握度
    （FSRS 可提取性优先、正确率兜底）按题目数加权的平均；
    该模块没有知识点关联数据时，回退到 attempts 正确率。
    """
    rows = safe_call(lambda: db.query_all(
        "SELECT q.category AS cat, COUNT(*) AS total, "
        "SUM(CASE WHEN a.is_correct THEN 1 ELSE 0 END) AS correct "
        "FROM attempts a JOIN questions q ON q.id = a.question_id "
        "GROUP BY q.category"), [])

    stat: dict[str, list[int]] = {}
    for r in rows:
        key = canonical_module(r["cat"] or "")
        if key is None:
            continue
        cur = stat.setdefault(key, [0, 0])
        cur[0] += int(r["total"] or 0)
        cur[1] += int(r["correct"] or 0)

    # 模块掌握度：知识点掌握度（FSRS 口径）按题目数加权平均
    tag_rows = safe_call(lambda: db.query_all(
        "SELECT id, category, question_count FROM knowledge_tags"), [])
    tags_by_module: dict[str, list[tuple[int, int]]] = {}
    for r in tag_rows:
        key = canonical_module(r["category"] or "")
        if key is None:
            continue
        tags_by_module.setdefault(key, []).append(
            (int(r["id"]), int(r["question_count"] or 0)))
    all_tag_ids = [kid for tags in tags_by_module.values() for kid, _ in tags]
    tag_mastery = knowledge_masteries(db, all_tag_ids) if all_tag_ids else {}

    def _module_mastery(key: str, fallback: float | None) -> float | None:
        """知识点加权掌握度；无知识点数据时回退 attempts 正确率。"""
        tags = [(kid, qc) for kid, qc in tags_by_module.get(key, []) if qc > 0]
        total_q = sum(qc for _, qc in tags)
        if not tags or total_q == 0:
            return fallback
        return sum(tag_mastery.get(kid, 0.0) * qc for kid, qc in tags) / total_q

    # 题库覆盖：模块下有没有题（决定"去练习"按钮是否可用）
    qrows = safe_call(lambda: db.query_all(
        "SELECT category, COUNT(*) AS c FROM questions GROUP BY category"), [])
    bank: dict[str, int] = {}
    bank_cat: dict[str, str] = {}       # 模块 → 题最多的原始分类名（练习页 special 模式用）
    bank_cat_max: dict[str, int] = {}
    for r in qrows:
        key = canonical_module(r["category"] or "")
        if key is None:
            continue
        cnt = int(r["c"] or 0)
        bank[key] = bank.get(key, 0) + cnt
        if r["category"] and cnt > bank_cat_max.get(key, 0):
            bank_cat[key] = r["category"]
            bank_cat_max[key] = cnt

    prereqs_of: dict[str, list[str]] = {}
    for src, dst in EDGES:
        prereqs_of.setdefault(dst, []).append(src)

    def _status(total: int, acc: float) -> str:
        if total == 0:
            return "unlearned"
        if total < 5:
            return "sampling"   # 样本太少，先多做几题
        if acc < 0.6:
            return "weak"
        if acc < 0.85:
            return "ok"
        return "strong"

    nodes = []
    node_by_key: dict[str, dict[str, Any]] = {}
    for m in MODULES:
        total, correct = stat.get(m["key"], [0, 0])
        fallback = correct / total if total else None
        mastery = _module_mastery(m["key"], fallback)
        node = {
            **m,
            "attempts": total,
            # accuracy 保留给旧前端；mastery 为统一口径后的正式字段，两者数值相同
            "accuracy": round(mastery, 3) if mastery is not None else None,
            "mastery": round(mastery, 3) if mastery is not None else None,
            "label": mastery_label(mastery) if mastery is not None else None,
            "status": _status(total, mastery or 0.0),
            "prereqs": prereqs_of.get(m["key"], []),
            "question_count": bank.get(m["key"], 0),
            "bank_category": bank_cat.get(m["key"], m["name"]),
        }
        nodes.append(node)
        node_by_key[m["key"]] = node

    # 补救建议：薄弱模块 → 找掌握不牢的前置
    recommendations = []
    for node in nodes:
        if node["status"] != "weak":
            continue
        fix = None
        for pk in node["prereqs"]:
            p = node_by_key[pk]
            if p["status"] in ("weak", "unlearned", "sampling"):
                fix = p
                break
        if fix is not None:
            recommendations.append({
                "module": node["name"],
                "prereq": fix["name"],
                "prereq_key": fix["key"],
                "bank_category": fix["bank_category"],
                "reason": (f"「{node['name']}」正确率 "
                           f"{round((node['accuracy'] or 0) * 100)}%，"
                           f"其前置「{fix['name']}」也不牢——先补前置，事半功倍"),
            })
        else:
            recommendations.append({
                "module": node["name"],
                "prereq": None,
                "prereq_key": None,
                "bank_category": node["bank_category"],
                "reason": (f"「{node['name']}」正确率 "
                           f"{round((node['accuracy'] or 0) * 100)}%，"
                           "前置都已掌握——直接在本模块加练"),
            })

    return {
        "nodes": nodes,
        "edges": [{"from": s, "to": t} for s, t in EDGES],
        "recommendations": recommendations,
    }
