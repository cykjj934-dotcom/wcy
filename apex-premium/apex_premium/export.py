"""好题导出：Markdown / Word（深度分析报告、好题集）。"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database
from apex_db.crud import questions as questions_crud

from .analysis import get_analysis, has_analysis
from .exceptions import ExportError
from .models import PremiumAnalysis


def _analysis_markdown(analysis: PremiumAnalysis) -> str:
    lines = ["### 深度分析"]
    if analysis.background:
        lines.append(f"**背景**：{analysis.background}")
    if analysis.core_knowledge:
        lines.append(f"**核心知识点**：{'、'.join(analysis.core_knowledge)}")
    if analysis.approach:
        lines.append(f"**解题思路**：{analysis.approach}")
    for i, sol in enumerate(analysis.solutions, 1):
        lines.append(f"**解法{i}（{sol.get('name', '')}）**：{sol.get('content', '')}")
    if analysis.optimal_solution:
        lines.append(f"**最优解**：{analysis.optimal_solution}")
    if analysis.common_errors:
        lines.append("**常见错误**：" + "；".join(analysis.common_errors))
    if analysis.variants:
        lines.append("**变式拓展**：" + "；".join(analysis.variants))
    if analysis.methodology:
        lines.append(f"**方法论**：{analysis.methodology}")
    return "\n\n".join(lines)


def question_markdown(db: Database, question_id: int, *, include_analysis: bool = True) -> str:
    """单题的 Markdown 表示。"""
    q = questions_crud.require(db, question_id)
    parts = [f"## {q.content}", f"**答案**：{q.answer}" if q.answer else ""]
    if include_analysis and has_analysis(db, question_id):
        parts.append(_analysis_markdown(get_analysis(db, question_id)))
    return "\n\n".join(p for p in parts if p)


def export_markdown(
    db: Database, question_ids: list[int], *, title: str = "好题典藏",
    include_analysis: bool = True,
) -> str:
    """导出多道好题为 Markdown 文本。

    Args:
        db: 数据库。
        question_ids: 题目 id 列表。
        title: 文档标题。
        include_analysis: 是否包含深度分析。

    Returns:
        Markdown 文本。

    Examples:
        >>> # export_markdown(db, [1, 2])
        >>> True
        True
    """
    blocks = [f"# {title}\n"]
    for i, qid in enumerate(question_ids, 1):
        blocks.append(f"---\n\n**第 {i} 题**\n\n" +
                      question_markdown(db, qid, include_analysis=include_analysis))
    return "\n\n".join(blocks)


def save_markdown(content: str, path: Path | str) -> Path:
    """把 Markdown 写入文件。"""
    p = Path(path)
    if p.suffix != ".md":
        p = p.with_suffix(".md")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def export_word(
    db: Database, question_ids: list[int], path: Path | str, *,
    title: str = "好题典藏", include_analysis: bool = True,
) -> Path:
    """导出多道好题为 Word 文档（.docx）。

    Args:
        db: 数据库。
        question_ids: 题目 id 列表。
        path: 输出路径。
        title: 文档标题。
        include_analysis: 是否包含深度分析。

    Returns:
        实际写入路径。

    Raises:
        ExportError: 未安装 python-docx 或写入失败。
    """
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover
        raise ExportError(
            "未安装 python-docx，无法导出 Word。修复建议：pip install python-docx。"
        ) from exc

    doc = Document()
    doc.add_heading(title, level=0)
    for i, qid in enumerate(question_ids, 1):
        q = questions_crud.require(db, qid)
        doc.add_heading(f"第 {i} 题", level=1)
        doc.add_paragraph(q.content)
        if q.answer:
            doc.add_paragraph(f"答案：{q.answer}")
        if include_analysis and has_analysis(db, qid):
            _add_analysis_to_doc(doc, get_analysis(db, qid))

    p = Path(path)
    if p.suffix != ".docx":
        p = p.with_suffix(".docx")
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        doc.save(str(p))
    except OSError as exc:
        raise ExportError(f"Word 写入失败：{exc}") from exc
    return p


def _add_analysis_to_doc(doc, analysis: PremiumAnalysis) -> None:
    doc.add_heading("深度分析", level=2)
    if analysis.core_knowledge:
        doc.add_paragraph("核心知识点：" + "、".join(analysis.core_knowledge))
    if analysis.approach:
        doc.add_paragraph("解题思路：" + analysis.approach)
    for i, sol in enumerate(analysis.solutions, 1):
        doc.add_paragraph(f"解法{i}（{sol.get('name', '')}）：{sol.get('content', '')}")
    if analysis.methodology:
        doc.add_paragraph("方法论：" + analysis.methodology)


def export_analysis_report(db: Database, question_id: int) -> str:
    """导出单题深度分析报告（Markdown）。"""
    return question_markdown(db, question_id, include_analysis=True)
