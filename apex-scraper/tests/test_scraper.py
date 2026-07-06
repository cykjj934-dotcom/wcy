"""爬虫解析器与去重管线测试。"""

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from apex_db import Database, migrate

from apex_scraper.dedup import dedup_and_insert
from apex_scraper.models import ScrapedQuestion
from apex_scraper.parser import (
    _infer_category,
    _votes_to_difficulty,
    parse_generic_html,
    parse_stackexchange,
)


class TestParser:
    """解析器单元测试。"""

    def test_parse_se_summary(self, sample_html_se):
        """解析 StackExchange 题目列表。"""
        questions = parse_stackexchange(sample_html_se)
        assert len(questions) == 2
        assert "derivative" in questions[0].content.lower()
        assert questions[0].difficulty >= 0.5   # 15 votes → 0.6
        assert questions[1].difficulty == 0.45  # 5 votes → 0.45

    def test_parse_generic(self):
        """通用 HTML 解析器。"""
        html = """
        <html><body>
        <p>求函数 $f(x)=e^x - x$ 的最小值。</p>
        <p>最小值 $f(0)=1$。</p>
        <p>一些无关文本。</p>
        </body></html>
        """
        questions = parse_generic_html(html)
        assert len(questions) >= 1
        assert "$f(x)=e^x - x$" in questions[0].content

    def test_infer_category(self):
        """分类推断。"""
        assert _infer_category("find derivative of $x^2$") == "函数与导数"
        assert _infer_category("probability of rolling a 6") == "概率统计"
        assert _infer_category("prove by induction") == "推理与证明"

    def test_votes_to_difficulty(self):
        """投票→难度映射。"""
        assert _votes_to_difficulty(0) == 0.3
        assert _votes_to_difficulty(8) == 0.45
        assert _votes_to_difficulty(15) == 0.6
        assert _votes_to_difficulty(30) == 0.75
        assert _votes_to_difficulty(60) == 0.9


class TestDedup:
    """去重+入库集成测试。"""

    def test_dedup_insert_new_questions(self, sample_question_dicts):
        """新题应成功入库。"""
        db = Database(":memory:")
        db.initialize()
        migrate(db)

        questions = [
            ScrapedQuestion(
                content=q["content"],
                answer=q["answer"],
                category=q["category"],
                difficulty=q["difficulty"],
                source_name=q["source_name"],
            )
            for q in sample_question_dicts
        ]

        result = dedup_and_insert(db, questions, dry_run=False)
        assert result.added == 2
        assert result.skipped_duplicates == 0

        # 验证已入库
        from apex_db.crud import questions as qc

        assert qc.count_all(db) == 2
        db.close()

    def test_dedup_skips_duplicates(self, sample_question_dicts):
        """重复题应被跳过。"""
        db = Database(":memory:")
        db.initialize()
        migrate(db)

        questions = [
            ScrapedQuestion(
                content=q["content"],
                answer=q["answer"],
                category=q["category"],
                difficulty=q["difficulty"],
                source_name=q["source_name"],
            )
            for q in sample_question_dicts
        ]

        # 第一次入库
        r1 = dedup_and_insert(db, questions, dry_run=False)
        assert r1.added == 2

        # 第二次入库相同题 → 全部跳过
        r2 = dedup_and_insert(db, questions, dry_run=False)
        assert r2.added == 0
        assert r2.skipped_duplicates == 2

        db.close()

    def test_dry_run_no_insert(self, sample_question_dicts):
        """dry_run 不应实际写入。"""
        db = Database(":memory:")
        db.initialize()
        migrate(db)

        questions = [
            ScrapedQuestion(
                content=q["content"],
                answer=q["answer"],
                category=q["category"],
                difficulty=q["difficulty"],
                source_name=q["source_name"],
            )
            for q in sample_question_dicts
        ]

        result = dedup_and_insert(db, questions, dry_run=True)
        assert result.added == 2  # 模拟计入

        from apex_db.crud import questions as qc

        assert qc.count_all(db) == 0  # 实际未写入
        db.close()

    def test_low_quality_filtered(self):
        """低质量题应被过滤。"""
        db = Database(":memory:")
        db.initialize()
        migrate(db)

        questions = [
            ScrapedQuestion(content="x", answer="y", difficulty=0.5),
            ScrapedQuestion(
                content="求函数 $f(x)=x^3$ 的单调区间。",
                answer="在 $\\mathbb{R}$ 上递增",
                difficulty=0.5,
            ),
        ]

        result = dedup_and_insert(db, questions, dry_run=False)
        assert result.added == 1
        assert result.skipped_low_quality == 1

        db.close()
