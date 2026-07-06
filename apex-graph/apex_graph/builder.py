"""图谱数据构建：从数据库构建题目图谱、知识点图谱、混合图谱。"""

from __future__ import annotations

from dataclasses import dataclass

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
    min_difficulty: float | None = None
    max_difficulty: float | None = None
    tag_id: int | None = None


def question_mastery(db: Database, question_id: int) -> float:
    """计算某题掌握度 0-1：优先用 FSRS 可提取性，否则用正确率。"""
    row = db.query_one(
        "SELECT retrievability FROM memory_states WHERE question_id = ?", (question_id,)
    )
    if row is not None and row["retrievability"]:
        return max(0.0, min(1.0, float(row["retrievability"])))
    q = db.query_one(
        "SELECT review_count, correct_count FROM questions WHERE id = ?", (question_id,)
    )
    if q and q["review_count"]:
        return round(q["correct_count"] / q["review_count"], 4)
    return 0.0


def knowledge_mastery(db: Database, knowledge_id: int) -> float:
    """知识点掌握度：其关联题目掌握度的平均。"""
    rows = db.query_all(
        "SELECT question_id FROM question_knowledge WHERE knowledge_id = ?", (knowledge_id,)
    )
    if not rows:
        return 0.0
    scores = [question_mastery(db, int(r["question_id"])) for r in rows]
    return round(sum(scores) / len(scores), 4)


def _question_rows(db: Database, flt: GraphFilter | None):
    sql = "SELECT * FROM questions"
    clauses: list[str] = []
    params: list[object] = []
    if flt and flt.category:
        clauses.append("category = ?")
        params.append(flt.category)
    if flt and flt.min_difficulty is not None:
        clauses.append("difficulty >= ?")
        params.append(flt.min_difficulty)
    if flt and flt.max_difficulty is not None:
        clauses.append("difficulty <= ?")
        params.append(flt.max_difficulty)
    if flt and flt.tag_id is not None:
        clauses.append(
            "id IN (SELECT question_id FROM question_tags WHERE tag_id = ?)"
        )
        params.append(flt.tag_id)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    return db.query_all(sql, tuple(params))


def build_question_graph(db: Database, flt: GraphFilter | None = None) -> GraphData:
    """构建题目图谱：节点=题目（大小=质量分，颜色=分类），边=双向链接。

    Args:
        db: 数据库。
        flt: 可选筛选条件。

    Returns:
        :class:`GraphData`。
    """
    rows = _question_rows(db, flt)
    nodes: list[Node] = []
    ids: set[int] = set()
    for r in rows:
        qid = int(r["id"])
        ids.add(qid)
        quality = float(r["quality_score"]) or float(r["comprehensiveness"])
        nodes.append(Node(
            id=f"q{qid}",
            label=_short(r["content"]),
            kind=NodeKind.QUESTION,
            size=10 + quality * 30,
            color=category_color(r["category"]),
            category=r["category"],
            mastery=question_mastery(db, qid),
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

    nodes: list[Node] = []
    ids: set[int] = set()
    for r in rows:
        kid = int(r["id"])
        ids.add(kid)
        m = knowledge_mastery(db, kid)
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
    # 共现边（同一题出现的知识点相关）。
    seen_pairs: set[tuple[int, int]] = set()
    co = db.query_all(
        "SELECT qk1.knowledge_id AS a, qk2.knowledge_id AS b "
        "FROM question_knowledge qk1 JOIN question_knowledge qk2 "
        "ON qk1.question_id = qk2.question_id AND qk1.knowledge_id < qk2.knowledge_id"
    )
    for r in co:
        a, b = int(r["a"]), int(r["b"])
        if a in ids and b in ids and (a, b) not in seen_pairs:
            seen_pairs.add((a, b))
            edges.append(Edge(f"k{a}", f"k{b}", weight=0.5, label="相关", edge_type="related"))
    return GraphData(nodes, edges)


def build_combined_graph(db: Database, flt: GraphFilter | None = None) -> GraphData:
    """构建题目 + 知识点混合图谱，边=题目所属知识点关联。"""
    q_graph = build_question_graph(db, flt)
    k_graph = build_knowledge_graph(db)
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
