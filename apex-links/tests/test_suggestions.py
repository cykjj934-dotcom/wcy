"""链接推荐测试。"""

from __future__ import annotations

from apex_db import Database
from apex_links import LinkManager, confirm_suggestion, suggest_links


def test_suggest_links_basic(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"], limit=10)
    assert suggestions  # 至少推荐了同分类/同考点的题
    target_ids = {s.to_question_id for s in suggestions}
    assert ids["q2"] in target_ids  # q2 与 q1 强关联


def test_suggestions_sorted_by_strength(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"])
    strengths = [s.strength for s in suggestions]
    assert strengths == sorted(strengths, reverse=True)


def test_suggestion_excludes_existing(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    mgr = LinkManager(seeded_db)
    mgr.add_link(ids["q1"], ids["q2"], "变式")
    suggestions = suggest_links(seeded_db, ids["q1"])
    # 已建链的 q2 不应再被推荐
    assert ids["q2"] not in {s.to_question_id for s in suggestions}


def test_suggestion_excludes_self(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"])
    assert ids["q1"] not in {s.to_question_id for s in suggestions}


def test_suggest_advanced_type(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"])
    # q1(0.3) 与 q3(0.9) 难度差大 -> 进阶
    q3_sug = [s for s in suggestions if s.to_question_id == ids["q3"]]
    if q3_sug:
        assert q3_sug[0].link_type == "进阶"


def test_confirm_suggestion(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"])
    assert suggestions
    link_id = confirm_suggestion(seeded_db, suggestions[0])
    assert link_id > 0
    # 确认后该链接存在
    mgr = LinkManager(seeded_db)
    assert any(v.other_id == suggestions[0].to_question_id
               for v in mgr.get_links(ids["q1"], "both"))


def test_suggest_respects_limit(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    suggestions = suggest_links(seeded_db, ids["q1"], limit=1)
    assert len(suggestions) <= 1


def test_suggest_min_strength_filter(seeded_db: Database) -> None:
    ids = seeded_db._ids  # type: ignore[attr-defined]
    # 高阈值应过滤掉弱关联
    high = suggest_links(seeded_db, ids["q1"], min_strength=0.95)
    assert all(s.strength >= 0.95 for s in high)
