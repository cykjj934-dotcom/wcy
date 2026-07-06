"""自动打标签：基于分类/知识点/解法/质量生成标签并落库。"""

from __future__ import annotations

from apex_db import Database
from apex_tags import TagManager

from .models import (
    ClassificationResult,
    KnowledgePoint,
    QualityAssessment,
    TagSuggestion,
)
from .rules import METHOD_KEYWORDS


def extract_methods(text: str) -> list[str]:
    """从文本识别解题方法标签。

    Examples:
        >>> extract_methods("利用分离参数并数形结合")
        ['分离参数', '数形结合']
    """
    found: list[str] = []
    for keyword, method in METHOD_KEYWORDS.items():
        if keyword in text and method not in found:
            found.append(method)
    return found


def generate_tags(
    *,
    classification: ClassificationResult | None = None,
    knowledge_points: list[KnowledgePoint] | None = None,
    methods: list[str] | None = None,
    quality: QualityAssessment | None = None,
) -> list[TagSuggestion]:
    """汇总各来源，生成标签建议（去重，带置信度与类别）。

    Returns:
        :class:`TagSuggestion` 列表。
    """
    suggestions: list[TagSuggestion] = []
    seen: set[str] = set()

    def _add(name: str, conf: float, kind: str) -> None:
        if name and name not in seen:
            seen.add(name)
            suggestions.append(TagSuggestion(name=name, confidence=round(conf, 4), kind=kind))

    if knowledge_points:
        for kp in knowledge_points:
            _add(kp.name, kp.importance, "knowledge")
    if methods:
        for m in methods:
            _add(m, 0.7, "method")
    if quality:
        if quality.is_good:
            _add("好题", quality.quality_score, "quality")
        if quality.is_classic:
            _add("经典题", 0.8, "quality")
        if quality.is_error_prone:
            _add("易错题", 0.75, "quality")
        if quality.is_mother:
            _add("母题", 0.7, "quality")
        if quality.is_trap:
            _add("陷阱题", 0.7, "quality")
    return suggestions


def apply_tags(
    db: Database,
    question_id: int,
    suggestions: list[TagSuggestion],
    *,
    min_confidence: float = 0.5,
) -> list[int]:
    """把置信度达标的标签建议落库并关联到题目。

    自动创建尚不存在的标签（按 kind 着色），返回已关联的标签 id 列表。

    Args:
        db: 数据库。
        question_id: 题目 id。
        suggestions: 标签建议。
        min_confidence: 应用阈值。

    Returns:
        关联的标签 id 列表。
    """
    mgr = TagManager(db)
    applied: list[int] = []
    for s in suggestions:
        if s.confidence < min_confidence:
            continue
        tag = mgr.find_by_name(s.name)
        if tag is None:
            tag = mgr.create_tag(s.name, color=_kind_color(s.kind))
        mgr.add_tag_to_question(question_id, tag.id)
        applied.append(tag.id)
    return applied


def _kind_color(kind: str) -> str:
    return {"knowledge": "#277DA1", "method": "#3A0CA3", "quality": "#E63946"}.get(
        kind, "#888888"
    )
