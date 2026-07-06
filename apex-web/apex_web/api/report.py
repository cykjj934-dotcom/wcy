"""Report Charts API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .context import get_db

router = APIRouter(tags=["report"])


@router.get("/report/charts")
def list_report_charts_api() -> dict[str, Any]:
    """列出所有报告图表。"""
    from apex_web.core.report import list_report_charts
    return list_report_charts()


@router.get("/report/chart/{chart_name}")
def generate_report_chart(chart_name: str) -> dict[str, Any]:
    """生成指定的报告图表（对接真实数据库）。"""
    from apex_web.core.report import (
        generate_streak_chart,
        generate_mastery_heatmap,
        generate_accuracy_chart,
    )

    db = get_db()
    try:
        if chart_name == 'streak':
            return generate_streak_chart(db)
        elif chart_name == 'mastery':
            return generate_mastery_heatmap(db)
        elif chart_name == 'accuracy':
            return generate_accuracy_chart(db)
        else:
            return {"success": False, "error": f"未知图表：{chart_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/report/summary")
def get_report_summary() -> dict[str, Any]:
    """返回学习摘要 JSON，供前端导出与自定义展示。"""
    from apex_web.core.report import get_summary_data
    try:
        return get_summary_data(get_db())
    except Exception as e:
        return {"error": str(e), "generated_at": __import__("datetime").datetime.now().isoformat()}
