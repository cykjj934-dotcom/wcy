"""个人避坑手册生成。

读取本期错题数据，自动生成专属个人避坑手册：不是笼统的「你要细心」，而是具体到
高频错误的典型场景、根本原因、避坑口诀与对应练习。纯规则映射，确定性、瞬时。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_logger import get_logger

from .methodology import extract_period_methodology
from .models import FrequentError, Handbook, MasteryChange, Overview, Period
from .statistics import compute_overview, error_frequency
from .weak_point import push_for_weak_points

_logger = get_logger("apex.review_engine")

# 错误类型关键词 → (根本原因, 避坑口诀)。按关键词匹配，兼容 MistakeType 值与描述性名称。
_AVOIDANCE: list[tuple[str, str, str]] = [
    ("定义域", "对各函数定义域条件记忆不牢", "对数真数大于0，分母不能等于0，根号里面非负"),
    ("分类", "思维不严谨，漏掉特殊情况", "先特殊，后一般；先系数，后判别"),
    ("计算", "跳步、心算、不检查", "不跳步、写整齐、算完代回去验"),
    ("粗心", "跳步、心算、不检查", "不跳步、写整齐、算完代回去验"),
    ("概念", "基本概念理解有偏差", "概念先理清，定义记牢固，多举例对照"),
    ("审题", "读题不仔细，看错条件", "圈关键、标条件、看清楚问什么"),
    ("思路", "方法选择不当或思路不清", "先定型再选法，想不通就换个角度"),
    ("陷阱", "未识别出题陷阱", "警惕特殊值、边界与隐含条件"),
]


def _root_and_avoidance(error_type: str) -> tuple[str, str]:
    for keyword, root, avoid in _AVOIDANCE:
        if keyword in error_type:
            return root, avoid
    return "该类错误需要针对性巩固", "放慢速度，逐步检查，错后归因"


def _fill_local(top_errors: list[FrequentError]) -> None:
    for err in top_errors:
        root, avoid = _root_and_avoidance(err.error_type)
        err.root_cause = root
        err.avoidance = avoid


def compute_mastery_changes(
    db: Database, prev: dict[int, float], curr: dict[int, float], *, limit: int = 10
) -> list[MasteryChange]:
    """对比前后两次掌握度快照，得出变化（仅含有前值的知识点）。"""
    changes: list[MasteryChange] = []
    for kid, after in curr.items():
        if kid not in prev:
            continue
        before = prev[kid]
        delta = after - before
        direction = "up" if delta > 0.02 else ("down" if delta < -0.02 else "flat")
        tag = knowledge_crud.get(db, kid)
        changes.append(
            MasteryChange(
                knowledge_id=kid, name=tag.name if tag else f"知识点{kid}",
                before=before, after=after, direction=direction,
            )
        )
    # 变化幅度大的排前面（下降优先提醒）。
    changes.sort(key=lambda c: (c.direction != "down", -abs(c.delta)))
    return changes[:limit]


def _next_focus(top_errors: list[FrequentError], pushes: list) -> list[str]:
    focus: list[str] = []
    for err in top_errors[:2]:
        focus.append(f"攻克：{err.error_type}（{('、'.join(err.scenarios) or '相关题型')}）")
    for push in pushes[:2]:
        focus.append(f"巩固：{push.name}（推荐 {len(push.recommended_question_ids)} 道题）")
    if not focus:
        focus.append("保持节奏，挑战更高难度题目")
    return focus


def generate_handbook(
    db: Database,
    period: Period,
    *,
    prev_snapshot: dict[int, float] | None = None,
    curr_snapshot: dict[int, float] | None = None,
) -> Handbook:
    """生成个人避坑手册。

    Args:
        db: 数据库。
        period: 复盘周期。
        prev_snapshot / curr_snapshot: 掌握度前后快照（用于掌握度变化）。

    Returns:
        :class:`Handbook`。
    """
    overview: Overview = compute_overview(db, period)
    top_errors = error_frequency(db, period, top=5)
    _fill_local(top_errors)
    methodology = extract_period_methodology(db, period)
    pushes = push_for_weak_points(db, top=5)

    mastery_changes: list[MasteryChange] = []
    if prev_snapshot is not None and curr_snapshot is not None:
        mastery_changes = compute_mastery_changes(db, prev_snapshot, curr_snapshot)

    next_focus = _next_focus(top_errors, pushes)

    return Handbook(
        period=period, overview=overview, top_errors=top_errors, methodology=methodology,
        mastery_changes=mastery_changes, next_focus=next_focus, source="local",
    )


def render_handbook_markdown(handbook: Handbook) -> str:
    """把避坑手册渲染为 Markdown（📖 模板）。"""
    o = handbook.overview
    lines = [f"📖 {handbook.period.label}个人避坑手册", "━" * 20, ""]
    lines.append("📊 本期概览")
    lines.append(f"  做题：{o.total} 道")
    lines.append(f"  正确：{o.correct} 道（{o.accuracy:.1%}）")
    lines.append(f"  错题：{o.wrong} 道")
    lines.append(f"  新知识点：{o.new_knowledge} 个")
    lines.append("")

    if handbook.top_errors:
        lines.append(f"🎯 高频错误 TOP {len(handbook.top_errors)}")
        for err in handbook.top_errors:
            lines.append("")
            lines.append(f"  {err.rank}. 【{err.error_type}】×{err.count} 次")
            if err.scenarios:
                lines.append(f"     典型场景：{'、'.join(err.scenarios)}")
            lines.append(f"     根本原因：{err.root_cause}")
            lines.append(f"     避坑口诀：\"{err.avoidance}\"")
            if err.recommended_question_ids:
                lines.append(f"     对应练习：推荐 {len(err.recommended_question_ids)} 道题")
        lines.append("")

    if handbook.methodology:
        lines.append("💡 方法论提炼")
        lines.extend(f"  {i}. {m}" for i, m in enumerate(handbook.methodology, 1))
        lines.append("")

    if handbook.mastery_changes:
        lines.append("📈 知识掌握度变化")
        for c in handbook.mastery_changes:
            arrow = {"up": "上升", "down": "下降", "flat": "持平"}[c.direction]
            mark = " ← 注意" if c.direction == "down" else ""
            lines.append(f"  {arrow}：{c.name}（{c.before:.0%} → {c.after:.0%}）{mark}")
        lines.append("")

    if handbook.next_focus:
        lines.append("🎯 下期重点")
        lines.extend(f"  {i}. {f}" for i, f in enumerate(handbook.next_focus, 1))
    return "\n".join(lines)
