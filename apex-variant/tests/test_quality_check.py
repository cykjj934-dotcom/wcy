"""apex-variant 质量评估测试。"""

from __future__ import annotations

from apex_deepseek import Problem

from apex_variant import (
    VariantCandidate,
    VariantGrade,
    VariantType,
    check_variant_quality,
    grade_for_similarity,
)


class TestGradeForSimilarity:
    def test_excellent(self) -> None:
        assert grade_for_similarity(0.4) is VariantGrade.EXCELLENT

    def test_good(self) -> None:
        assert grade_for_similarity(0.6) is VariantGrade.GOOD

    def test_poor(self) -> None:
        assert grade_for_similarity(0.8) is VariantGrade.POOR

    def test_boundary_05_is_excellent(self) -> None:
        assert grade_for_similarity(0.5) is VariantGrade.EXCELLENT

    def test_boundary_07_is_good(self) -> None:
        assert grade_for_similarity(0.7) is VariantGrade.GOOD


class TestGradeProperties:
    def test_excellent_and_good_acceptable(self) -> None:
        assert VariantGrade.EXCELLENT.acceptable
        assert VariantGrade.GOOD.acceptable

    def test_poor_not_acceptable(self) -> None:
        assert not VariantGrade.POOR.acceptable


class TestCheckVariantQuality:
    def test_good_variant_different_scene(self) -> None:
        original = Problem(content="求 y = log2(x^2 - 2x - 3) 的定义域")
        variant = VariantCandidate(content=r"求 y = \sqrt{2^x - 4} 的定义域", difficulty=0.55)
        q = check_variant_quality(original, variant, VariantType.DOMAIN_TRAP)
        assert q.is_good_variant
        assert q.grade in (VariantGrade.EXCELLENT, VariantGrade.GOOD)
        assert bool(q) is q.is_good_variant

    def test_poor_variant_number_change(self) -> None:
        original = Problem(content="求 y = log2(x^2 - 2x - 3) 的定义域")
        variant = VariantCandidate(content="求 y = log2(x^2 - 4x - 5) 的定义域")
        q = check_variant_quality(original, variant, VariantType.DOMAIN_TRAP)
        assert not q.is_good_variant
        assert q.grade is VariantGrade.POOR
        assert any("过于相似" in s for s in q.improvement_suggestions)

    def test_structural_same_rejected(self) -> None:
        original = Problem(content="化简 $a^2 - b^2$")
        variant = VariantCandidate(content="化简 $a^2 - b^2$")
        q = check_variant_quality(original, variant, VariantType.CONCEPT_ANGLE)
        assert q.structural_same is True
        assert not q.is_good_variant
        assert any("结构" in s for s in q.improvement_suggestions)

    def test_difficulty_delta(self) -> None:
        original = Problem(content="求三角函数最值", difficulty=0.4)
        variant = VariantCandidate(content="证明数列单调有界并求极限", difficulty=0.8)
        q = check_variant_quality(original, variant, VariantType.METHOD_SWITCH)
        assert abs(q.difficulty_delta - 0.4) < 1e-9
        assert any("难度提升较大" in s for s in q.improvement_suggestions)

    def test_too_low_similarity_warns(self) -> None:
        original = Problem(content="aaa")
        variant = VariantCandidate(content="证明数列单调有界并求极限值范围")
        q = check_variant_quality(original, variant, VariantType.METHOD_SWITCH)
        assert any("跑题" in s for s in q.improvement_suggestions)

    def test_accepts_question_like_object(self) -> None:
        # 鸭子类型：任何含 content/answer/difficulty 的对象都能用。
        from apex_db.models import Question

        original = Question(content="求 y = log2(x^2 - 2x - 3) 的定义域", answer="", difficulty=0.5)
        variant = VariantCandidate(content=r"求 y = 1/\log_3(x - 1) 的定义域", difficulty=0.6)
        q = check_variant_quality(original, variant, VariantType.DOMAIN_TRAP)
        assert isinstance(q.similarity_score, float)
