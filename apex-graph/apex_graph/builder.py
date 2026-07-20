"""图谱数据构建：从数据库构建题目图谱、知识点图谱、混合图谱。

掌握度计算全链路批量化：每个 build_* 只发起常数条 SQL（与题目/知识点数量无关）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from apex_db import Database

from .models import (
    Edge,
    GraphData,
    Node,
    NodeKind,
    category_color,
    mastery_color,
)


@dataclass(slots=True)
class GraphFilter:
    """图谱筛选条件。"""

    category: str | None = None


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


def _question_rows(db: Database, flt: GraphFilter | None):
    sql = "SELECT * FROM questions"
    params: tuple = ()
    if flt and flt.category:
        sql += " WHERE category = ?"
        params = (flt.category,)
    return db.query_all(sql, params)


def build_question_graph(db: Database, flt: GraphFilter | None = None) -> GraphData:
    """构建题目图谱：节点=题目（大小=质量分，颜色=分类），边=双向链接。

    Args:
        db: 数据库。
        flt: 可选筛选条件。

    Returns:
        :class:`GraphData`。
    """
    rows = _question_rows(db, flt)
    ids = {int(r["id"]) for r in rows}
    masteries = question_masteries(db, ids)

    nodes: list[Node] = []
    for r in rows:
        qid = int(r["id"])
        quality = float(r["quality_score"]) or float(r["comprehensiveness"])
        nodes.append(Node(
            id=f"q{qid}",
            label=_short(r["content"]),
            kind=NodeKind.QUESTION,
            size=10 + quality * 30,
            color=category_color(r["category"]),
            mastery=masteries.get(qid, 0.0),
            meta={"difficulty": r["difficulty"], "is_classic": bool(r["is_classic"])},
        ))

    edges: list[Edge] = []
    for r in db.query_all("SELECT * FROM links"):
        f, t = int(r["from_question_id"]), int(r["to_question_id"])
        if f in ids and t in ids:
            edges.append(Edge(
                source=f"q{f}", target=f"q{t}", weight=float(r["strength"]),
                label=r["link_type"], edge_type=r["link_type"],
            ))
    return GraphData(nodes, edges)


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


def build_combined_graph(db: Database, flt: GraphFilter | None = None) -> GraphData:
    """构建题目 + 知识点混合图谱，边=题目所属知识点关联。

    筛选条件同时作用于题目与知识点：带 category 时只保留该分类下的
    题目和知识点，避免"筛了题目却涌入全量知识点"的语义错误。
    """
    q_graph = build_question_graph(db, flt)
    k_graph = build_knowledge_graph(db, category=flt.category if flt else None)
    nodes = q_graph.nodes + k_graph.nodes
    edges = list(q_graph.edges) + list(k_graph.edges)

    q_ids = {n.id for n in q_graph.nodes}
    k_ids = {n.id for n in k_graph.nodes}
    for r in db.query_all("SELECT question_id, knowledge_id, importance FROM question_knowledge"):
        qn, kn = f"q{int(r['question_id'])}", f"k{int(r['knowledge_id'])}"
        if qn in q_ids and kn in k_ids:
            edges.append(Edge(qn, kn, weight=float(r["importance"]),
                              label="考查", edge_type="covers"))
    return GraphData(nodes, edges)


def _short(text: str, n: int = 20) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n] + "…"
