"""图谱数据构建：掌握度批量计算 + 知识点图谱（掌握总览数据源）。

掌握度计算全链路批量化：build_knowledge_graph 只发起常数条 SQL
（与题目/知识点数量无关）。
"""

from __future__ import annotations

from typing import Iterable

from apex_db import Database

from .models import (
    Edge,
    GraphData,
    Node,
    NodeKind,
    mastery_color,
)


def _placeholders(count: int) -> str:
    return ", ".join("?" * count)


def question_masteries(db: Database, question_ids: Iterable[int]) -> dict[int, float]:
    """批量计算题目掌握度，语义与单题版 :func:`question_mastery` 完全一致。

    至多两条 SQL（memory_states 一次、questions 一次），返回 ``{question_id: mastery}``；
    没有任何记录的题目不出现在结果中（调用方按 0.0 处理）。
    """
    ids = list({int(i) for i in question_ids})
    if not ids:
        return {}
    scores: dict[int, float] = {}
    for r in db.query_all(
        f"SELECT question_id, retrievability FROM memory_states "
        f"WHERE question_id IN ({_placeholders(len(ids))})",
        tuple(ids),
    ):
        # retrievability 为空/0 时回退到正确率，与单题语义一致。
        if r["retrievability"]:
            scores[int(r["question_id"])] = max(0.0, min(1.0, float(r["retrievability"])))
    remaining = [i for i in ids if i not in scores]
    if remaining:
        for r in db.query_all(
            f"SELECT id, review_count, correct_count FROM questions "
            f"WHERE id IN ({_placeholders(len(remaining))})",
            tuple(remaining),
        ):
            if r["review_count"]:
                scores[int(r["id"])] = round(r["correct_count"] / r["review_count"], 4)
    return scores


def knowledge_masteries(db: Database, knowledge_ids: Iterable[int]) -> dict[int, float]:
    """批量计算知识点掌握度，语义与单知识点版 :func:`knowledge_mastery` 完全一致。

    常数条 SQL：知识点-题目关联一次 + 题目掌握度批量（至多两条）。
    没有关联题目的知识点不出现在结果中（调用方按 0.0 处理）。
    """
    ids = list({int(i) for i in knowledge_ids})
    if not ids:
        return {}
    grouped: dict[int, list[int]] = {}
    for r in db.query_all(
        f"SELECT knowledge_id, question_id FROM question_knowledge "
        f"WHERE knowledge_id IN ({_placeholders(len(ids))})",
        tuple(ids),
    ):
        grouped.setdefault(int(r["knowledge_id"]), []).append(int(r["question_id"]))
    all_qids = {qid for qids in grouped.values() for qid in qids}
    qm = question_masteries(db, all_qids)
    return {
        kid: round(sum(qm.get(qid, 0.0) for qid in qids) / len(qids), 4)
        for kid, qids in grouped.items()
    }


def question_mastery(db: Database, question_id: int) -> float:
    """计算某题掌握度 0-1：优先用 FSRS 可提取性，否则用正确率。"""
    return question_masteries(db, (question_id,)).get(int(question_id), 0.0)


def knowledge_mastery(db: Database, knowledge_id: int) -> float:
    """知识点掌握度：其关联题目掌握度的平均。"""
    return knowledge_masteries(db, (knowledge_id,)).get(int(knowledge_id), 0.0)


def build_knowledge_graph(db: Database, category: str | None = None) -> GraphData:
    """构建知识点图谱：节点=知识点（大小=题目数，颜色=掌握度），边=层级/共现。

    Args:
        db: 数据库。
        category: 仅构建某一级分类的知识点。

    Returns:
        :class:`GraphData`。
    """
    sql = "SELECT * FROM knowledge_tags"
    params: tuple = ()
    if category:
        sql += " WHERE category = ?"
        params = (category,)
    rows = db.query_all(sql, params)

    ids = {int(r["id"]) for r in rows}
    masteries = knowledge_masteries(db, ids)

    nodes: list[Node] = []
    for r in rows:
        kid = int(r["id"])
        m = masteries.get(kid, 0.0)
        nodes.append(Node(
            id=f"k{kid}",
            label=r["name"],
            kind=NodeKind.KNOWLEDGE,
            size=10 + int(r["question_count"]) * 5,
            color=mastery_color(m),
            category=r["category"],
            mastery=m,
            meta={"importance": r["importance"], "question_count": r["question_count"]},
        ))

    edges: list[Edge] = []
    # 层级边（前置/后续）。
    for r in rows:
        kid = int(r["id"])
        if r["parent_id"] and int(r["parent_id"]) in ids:
            edges.append(Edge(f"k{int(r['parent_id'])}", f"k{kid}",
                              weight=1.0, label="包含", edge_type="hierarchy"))
    # 共现边（同一题出现的知识点相关）。WHERE 限定在当前知识点集合内，
    # 避免全表自连接放大；被过滤掉的配对本就不会成边，边语义不变。
    if ids:
        seen_pairs: set[tuple[int, int]] = set()
        ph = _placeholders(len(ids))
        co = db.query_all(
            "SELECT qk1.knowledge_id AS a, qk2.knowledge_id AS b "
            "FROM question_knowledge qk1 JOIN question_knowledge qk2 "
            "ON qk1.question_id = qk2.question_id AND qk1.knowledge_id < qk2.knowledge_id "
            f"WHERE qk1.knowledge_id IN ({ph}) AND qk2.knowledge_id IN ({ph})",
            tuple(ids) + tuple(ids),
        )
        for r in co:
            a, b = int(r["a"]), int(r["b"])
            if (a, b) not in seen_pairs:
                seen_pairs.add((a, b))
                edges.append(Edge(f"k{a}", f"k{b}", weight=0.5, label="相关", edge_type="related"))
    return GraphData(nodes, edges)


# v8.2：build_question_graph / build_combined_graph / GraphFilter 已删——
# 唯二调用方（力导向图端点 GET / 与图论洞察 GET /insights）随图谱页
# 重构一并移除。本包现在只负责掌握度计算与知识点图（掌握总览数据源）。
