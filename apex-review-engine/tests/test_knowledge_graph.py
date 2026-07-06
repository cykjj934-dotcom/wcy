"""apex-review-engine 知识图谱 + 薄弱点测试。"""

from __future__ import annotations

from apex_db import Database

from apex_review_engine import (
    analyze_weak_points,
    build_mastery_graph,
    graph_summary,
    graph_with_pushes,
    mastery_level,
    push_for_weak_points,
    recommend_path,
    render_graph_html,
    render_graph_mermaid,
    save_graph_html,
    weak_nodes,
)


class TestMasteryLevel:
    def test_levels(self) -> None:
        assert mastery_level(0.3) == "red"
        assert mastery_level(0.7) == "yellow"
        assert mastery_level(0.9) == "green"

    def test_boundaries(self) -> None:
        assert mastery_level(0.6) == "yellow"  # 0.6 不再是 red
        assert mastery_level(0.8) == "green"


class TestKnowledgeGraph:
    def test_build(self, review_db: Database) -> None:
        graph = build_mastery_graph(review_db, category="函数")
        assert graph.nodes  # 有节点

    def test_render_html(self, review_db: Database) -> None:
        html = render_graph_html(review_db, category="函数")
        assert "vis-network" in html

    def test_render_mermaid(self, review_db: Database) -> None:
        mermaid = render_graph_mermaid(review_db, category="函数")
        assert "graph" in mermaid

    def test_save_html(self, review_db: Database, tmp_path) -> None:
        path = save_graph_html(review_db, tmp_path / "graph.html", category="函数")
        assert path.exists() and path.read_text(encoding="utf-8")

    def test_weak_nodes(self, review_db: Database) -> None:
        graph = build_mastery_graph(review_db, category="函数")
        weak = weak_nodes(graph)
        # 没复习过 → 掌握度低 → 薄弱节点存在。
        assert all(n.mastery is None or n.mastery < 0.6 for n in weak)

    def test_graph_summary(self, review_db: Database) -> None:
        summary = graph_summary(review_db, category="函数")
        assert set(summary) == {"red", "yellow", "green", "unknown"}
        assert sum(summary.values()) >= 1

    def test_graph_with_pushes(self, review_db: Database) -> None:
        graph, pushes = graph_with_pushes(review_db, category="函数")
        assert graph.nodes
        assert isinstance(pushes, list)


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
