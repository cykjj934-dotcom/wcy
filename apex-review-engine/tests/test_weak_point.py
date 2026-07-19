"""apex-review-engine 薄弱点分析与推送测试。"""

from __future__ import annotations

from apex_db import Database

from apex_review_engine import (
    analyze_weak_points,
    mastery_level,
    push_for_weak_points,
    recommend_path,
)


class TestMasteryLevel:
    def test_levels(self) -> None:
        assert mastery_level(0.3) == "red"
        assert mastery_level(0.7) == "yellow"
        assert mastery_level(0.9) == "green"

    def test_boundaries(self) -> None:
        assert mastery_level(0.6) == "yellow"  # 0.6 不再是 red
        assert mastery_level(0.8) == "green"


class TestWeakPoints:
    def test_analyze(self, review_db: Database) -> None:
        weak = analyze_weak_points(review_db)
        assert any(w.name == "对数函数" for w in weak)

    def test_push(self, review_db: Database) -> None:
        pushes = push_for_weak_points(review_db)
        assert pushes
        log = next(p for p in pushes if p.name == "对数函数")
        assert log.level in ("red", "yellow")
        assert log.recommended_question_ids
        assert log.suggestion

    def test_push_red_gets_5(self, review_db: Database) -> None:
        # 对数函数 3 道题、未复习 → red，推荐至多 5（题不足取全部）。
        pushes = push_for_weak_points(review_db)
        log = next(p for p in pushes if p.name == "对数函数")
        assert len(log.recommended_question_ids) <= 5

    def test_recommend_path(self, review_db: Database) -> None:
        path = recommend_path(review_db, review_db._ids["k_log"])
        assert path == ["函数", "对数函数"]

    def test_recommend_path_missing(self, review_db: Database) -> None:
        assert recommend_path(review_db, 9999) == []
