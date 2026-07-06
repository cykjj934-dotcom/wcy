"""apex-methodology 方法论提炼 / 方法论库测试。"""

from __future__ import annotations

import time

import pytest

from apex_db import Database

from apex_methodology import (
    MethodologyLibrary,
    MethodologyNotFoundError,
    extract_methodology,
)


class TestExtractMethodology:
    def test_local_extraction(self, seeded_db: Database) -> None:
        m = extract_methodology(seeded_db, "函数")
        assert m.category == "函数"
        assert m.methods  # 有方法
        assert m.general_steps and m.pitfalls and m.optimization_tips
        assert m.source == "local"

    def test_examples_prefer_premium(self, seeded_db: Database) -> None:
        m = extract_methodology(seeded_db, "函数")
        # q1 是好题，应在例题靠前。
        assert seeded_db._ids["q1"] in m.example_question_ids

    def test_pitfalls_from_mistakes(self, seeded_db: Database) -> None:
        m = extract_methodology(seeded_db, "函数")
        # q2 有计算错误/概念错误的 attempt。
        assert any("计算错误" in p or "概念错误" in p for p in m.pitfalls)

    def test_all_categories(self, seeded_db: Database) -> None:
        m = extract_methodology(seeded_db)
        assert m.category == "全部"
        assert m.methods

    def test_empty_db(self, db: Database) -> None:
        m = extract_methodology(db, "函数")
        assert m.methods == []
        assert m.general_steps  # 仍有通用步骤兜底

    def test_ai_enrichment(self, seeded_db: Database, make_client) -> None:
        payload = {
            "general_steps": ["第一步：定义域", "第二步：换元"],
            "pitfalls": ["忘记新变量范围"],
            "optimization_tips": ["优先数形结合"],
        }
        m = extract_methodology(seeded_db, "函数", client=make_client([payload]))
        assert m.source == "ai"
        assert m.general_steps == ["第一步：定义域", "第二步：换元"]
        assert m.pitfalls == ["忘记新变量范围"]

    def test_ai_failure_keeps_local(self, seeded_db: Database, make_client) -> None:
        m = extract_methodology(seeded_db, "函数", client=make_client([]))
        assert m.source == "local"


class TestMethodologyLibrary:
    def test_build_and_store(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        card = lib.build_and_store("函数")
        assert card.category == "函数"
        assert "函数" in lib.list_categories()

    def test_get_card(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        lib.build_and_store("函数")
        card = lib.get_card("函数")
        assert card.title == "函数解题方法论"
        assert card.methodology.methods

    def test_get_missing_raises(self, seeded_db: Database) -> None:
        with pytest.raises(MethodologyNotFoundError):
            MethodologyLibrary(seeded_db).get_card("不存在")

    def test_list_cards(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        lib.build_and_store("函数")
        lib.build_and_store("数列")
        assert len(lib.list_cards()) == 2

    def test_search(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        lib.build_and_store("函数")
        assert [c.category for c in lib.search("换元法")] == ["函数"]
        assert lib.search("") == []
        assert lib.search("绝不存在的关键词") == []

    def test_export_markdown(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        card = lib.build_and_store("函数")
        md = lib.export_markdown(card)
        assert "方法论卡片" in md and "标准步骤" in md and "常见陷阱" in md

    def test_card_roundtrip(self, seeded_db: Database) -> None:
        lib = MethodologyLibrary(seeded_db)
        original = lib.build_and_store("函数")
        loaded = lib.get_card("函数")
        assert loaded.to_dict() == original.to_dict()

    def test_submit_build_job(self, seeded_db: Database, job_manager) -> None:
        lib = MethodologyLibrary(seeded_db)
        job_id = lib.submit_build_job("函数")
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job.status.value == "completed"
        assert job.result_data["category"] == "函数"
