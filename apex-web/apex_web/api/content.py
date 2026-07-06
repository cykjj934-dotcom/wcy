"""Formulas (公式大全) and Knowledge (知识点讲解) APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter(tags=["formulas", "knowledge"])


# ── Formulas ──────────────────────────────────────────────────────
@router.get("/formulas/")
def list_formulas_api() -> dict[str, Any]:
    """获取所有公式。"""
    from apex_web.core.formulas import get_all_formulas
    return get_all_formulas()


@router.get("/formulas/search")
def search_formulas_api(q: str = "") -> dict[str, Any]:
    """搜索公式。"""
    from apex_web.core.formulas import search_formulas
    return search_formulas(q)


@router.get("/formulas/{formula_id}")
def get_formula_api(formula_id: str) -> dict[str, Any]:
    """获取单个公式详情。"""
    from apex_web.core.formulas import get_formula_by_id
    formula = get_formula_by_id(formula_id)
    if formula:
        return {"success": True, "formula": formula}
    else:
        return {"success": False, "error": "公式不存在"}


# ── Knowledge ─────────────────────────────────────────────────────
@router.get("/knowledge/")
def list_knowledge_api() -> dict[str, Any]:
    """获取所有知识点。"""
    from apex_web.core.knowledge import get_all_knowledge
    return get_all_knowledge()


@router.get("/knowledge/search")
def search_knowledge_api(q: str = "") -> dict[str, Any]:
    """搜索知识点。"""
    from apex_web.core.knowledge import search_knowledge
    return search_knowledge(q)


@router.get("/knowledge/{kp_id}")
def get_knowledge_api(kp_id: str) -> dict[str, Any]:
    """获取单个知识点详情。"""
    from apex_web.core.knowledge import get_knowledge_by_id
    kp = get_knowledge_by_id(kp_id)
    if kp:
        return {"success": True, "knowledge": kp}
    else:
        return {"success": False, "error": "知识点不存在"}
