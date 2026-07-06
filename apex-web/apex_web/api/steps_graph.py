"""Step-by-step and Knowledge Graph APIs."""

from __future__ import annotations

from typing import Any
from collections import defaultdict

from fastapi import APIRouter

from .context import get_db

router = APIRouter(tags=["steps", "knowledge-graph"])

# 知识点分类颜色映射（用于前端 D3 渲染）
_KG_CATEGORY_COLORS: dict[str, str] = {
    "集合与常用逻辑用语": "#ef4444",
    "不等式": "#f97316",
    "函数与导数": "#3b82f6",
    "三角函数": "#10b981",
    "数列": "#8b5cf6",
    "平面向量": "#06b6d4",
    "复数": "#ec4899",
    "立体几何": "#f59e0b",
    "平面解析几何": "#14b8a6",
    "概率统计": "#6366f1",
    "排列组合": "#a855f7",
    "推理与证明": "#f43f5e",
    "数学归纳法": "#0ea5e9",
    "坐标系与参数方程": "#84cc16",
    "极坐标": "#84cc16",
    "选修": "#94a3b8",
}


def _kg_category_color(category: str) -> str:
    """获取知识点分类颜色。"""
    if category in _KG_CATEGORY_COLORS:
        return _KG_CATEGORY_COLORS[category]
    for key, color in _KG_CATEGORY_COLORS.items():
        if category in key or key in category:
            return color
    return "#64748b"  # 默认灰色


@router.get("/kg/colors")
def get_kg_colors() -> dict[str, str]:
    """返回权威分类颜色映射（前端消费，避免硬编码重复）。"""
    return _KG_CATEGORY_COLORS


@router.get("/step-by-step/{qid}")
def get_step_by_step(qid: int, force: bool = False) -> dict[str, Any]:
    """获取分步解析（标注每一步定理/公理依据）。"""
    from apex_web.core.step_by_step import generate_step_by_step
    steps = generate_step_by_step(get_db(), qid, force_regenerate=force)
    return {"question_id": qid, "steps": steps, "count": len(steps)}


@router.get("/knowledge-graph/")
def get_knowledge_graph() -> dict[str, Any]:
    """知识点与题目关联的异构图谱数据（供前端 D3 渲染用）。"""
    db = get_db()

    # 1. 查询所有知识点节点
    tags_rows = db.query_all(
        "SELECT id, name, category, importance, parent_id FROM knowledge_tags ORDER BY id"
    )

    # 2. 查询所有题目节点
    questions_rows = db.query_all(
        "SELECT id, content, category, difficulty FROM questions ORDER BY id"
    )

    nodes = []
    for n in tags_rows:
        cat = n.get("category", "") or ""
        color = _kg_category_color(cat) if cat else "#64748b"
        nodes.append({
            "id": f"t{n['id']}",
            "label": n["name"],
            "type": "tag",
            "category": cat,
            "color": color,
            "importance": n.get("importance", 0.5),
            "parent_id": n.get("parent_id"),
            "group": cat or "other",
        })

    for q in questions_rows:
        clean_content = q["content"].replace("\n", " ").strip()
        label = f"Q{q['id']}: {clean_content[:12]}"
        if len(clean_content) > 12:
            label += "…"
        cat = q.get("category", "") or ""
        color = _kg_category_color(cat) if cat else "#64748b"
        nodes.append({
            "id": f"q{q['id']}",
            "label": label,
            "type": "question",
            "category": cat,
            "color": color,
            "importance": q.get("difficulty") or 0.5,
            "parent_id": None,
            "group": cat or "other",
        })

    valid_ids = {n["id"] for n in nodes}
    links = []
    seen_links = set()

    # 3. 知识点→题目练习跳转索引（按 category 聚合，供前端点击 tag 节点跳转练习页）
    category_question_index: dict[str, list[int]] = defaultdict(list)
    for q in questions_rows:
        cat = q.get("category", "") or ""
        if cat:
            category_question_index[cat].append(q["id"])

    # 4. 知识点层级关系边
    for n in tags_rows:
        if n["parent_id"]:
            source = f"t{n['parent_id']}"
            target = f"t{n['id']}"
            key = f"{source}-{target}"
            if key not in seen_links:
                seen_links.add(key)
                links.append({
                    "source": source, "target": target,
                    "link_type": "层级", "strength": 0.4,
                })

    # 5. 题目到知识点的考点边
    qk_rows = db.query_all(
        "SELECT question_id, knowledge_id, importance, role FROM question_knowledge"
    )
    for r in qk_rows:
        source = f"q{r['question_id']}"
        target = f"t{r['knowledge_id']}"
        key = f"{source}-{target}"
        if key not in seen_links and source in valid_ids and target in valid_ids:
            seen_links.add(key)
            links.append({
                "source": source, "target": target,
                "link_type": "同考点",
                "strength": r.get("importance") or 0.8,
            })

    # 6. 题目间关系边
    _LINK_TYPE_MAP = {
        "same_category": "同域",
        "shared_knowledge": "共享知识点",
    }
    links_rows = db.query_all(
        "SELECT from_question_id AS source, to_question_id AS target, link_type, strength FROM links"
    )
    for r in links_rows:
        source = f"q{r['source']}"
        target = f"q{r['target']}"
        key = f"{source}-{target}"
        if key not in seen_links and source in valid_ids and target in valid_ids:
            seen_links.add(key)
            raw_type = r["link_type"]
            links.append({
                "source": source, "target": target,
                "link_type": _LINK_TYPE_MAP.get(raw_type, raw_type),
                "strength": r["strength"],
            })

    return {
        "nodes": nodes,
        "links": links,
        "stats": {"node_count": len(nodes), "link_count": len(links)},
        "category_index": {cat: {"ids": ids, "count": len(ids)} for cat, ids in category_question_index.items()},
    }
