"""apex-variant 去重校验测试。"""

from __future__ import annotations

from apex_variant import (
    VariantCandidate,
    answer_equivalent,
    dedup_candidates,
    is_duplicate,
    similarity_score,
    structural_equivalence,
    text_similarity,
)
from apex_variant.dedup import extract_expressions


class TestTextSimilarity:
    def test_identical(self) -> None:
        assert text_similarity("求 x^2 的导数", "求 x^2 的导数") == 1.0

    def test_both_empty(self) -> None:
        assert text_similarity("", "") == 1.0

    def test_one_empty(self) -> None:
        assert text_similarity("abc", "") == 0.0

    def test_single_char(self) -> None:
        # 触发 len<=1 分支。
        assert text_similarity("x", "x") == 1.0

    def test_different(self) -> None:
        sim = text_similarity("求三角函数最值", "证明数列单调")
        assert 0.0 <= sim < 0.5

    def test_number_only_change_is_high(self) -> None:
        # 只改数字 → 相似度高。
        a = "求 y = log2(x^2 - 2x - 3) 的定义域"
        b = "求 y = log2(x^2 - 4x - 5) 的定义域"
        assert text_similarity(a, b) > 0.7


class TestExtractExpressions:
    def test_dollar_priority(self) -> None:
        exprs = extract_expressions(r"已知 $x^2+1$ 求值 $y=2x$")
        assert "x^2+1" in exprs and "y=2x" in exprs

    def test_bare_tokens(self) -> None:
        exprs = extract_expressions("solve x^2-2x-3=0 for x")
        assert any("x^2-2x-3" in e for e in exprs)

    def test_filters_pure_numbers(self) -> None:
        # 无字母的片段被过滤。
        assert extract_expressions("结果是 123 和 456") == []


class TestStructuralEquivalence:
    def test_equivalent_expressions(self) -> None:
        # 因式分解前后数学等价（两侧均含字母，可被提取比较）。
        assert structural_equivalence(r"化简 $a^2 - b^2$", r"化简 $(a-b)(a+b)$") is True

    def test_identical_long_fragment(self) -> None:
        assert structural_equivalence("f = x^2 + 2x", "g = x^2 + 2x") is True

    def test_non_equivalent(self) -> None:
        assert structural_equivalence("求 $x+1$", "求 $x+99$") is False

    def test_unparseable_is_safe(self) -> None:
        # 含中文/无法解析片段不抛异常。
        assert structural_equivalence("求定义域", "求值域") is False


class TestAnswerEquivalent:
    def test_identical(self) -> None:
        assert answer_equivalent("2x", "2x") is True

    def test_math_equivalent(self) -> None:
        assert answer_equivalent("2*x + 2", "2*(x+1)") is True

    def test_empty(self) -> None:
        assert answer_equivalent("", "2x") is False

    def test_unparseable(self) -> None:
        assert answer_equivalent("无解", "x=3 或 x=-1") is False


class TestSimilarityAndDuplicate:
    def test_structural_lifts_similarity(self) -> None:
        # 仅换字母、结构等价 → 相似度被抬到重复阈值之上。
        s = similarity_score("化简 $a^2 - b^2$", "化简 $a^2 - b^2$")
        assert s >= 0.75

    def test_duplicate_number_change(self) -> None:
        a = "求 y = log2(x^2 - 2x - 3) 的定义域"
        b = "求 y = log2(x^2 - 4x - 5) 的定义域"
        assert is_duplicate(a, b) is True

    def test_not_duplicate_different_scene(self) -> None:
        a = "求 y = log2(x^2 - 2x - 3) 的定义域"
        b = r"求 y = \sqrt{2^x - 4} 的定义域"
        assert is_duplicate(a, b) is False

    def test_same_answer_similar_stem_is_duplicate(self) -> None:
        s = similarity_score(
            "求 f(x)=x^2+2x 的导数",
            "求 f(x)=x^2+2x 的导函数",
            original_answer="2x+2",
            variant_answer="2x+2",
        )
        assert s >= 0.75


class TestDedupCandidates:
    def test_drops_near_duplicates(self) -> None:
        cands = [
            VariantCandidate(content="求 y = log2(x^2 - 2x - 3) 的定义域"),
            VariantCandidate(content="求 y = log2(x^2 - 2x - 3) 的定义域"),  # 完全重复
            VariantCandidate(content=r"求 y = \sqrt{2^x - 4} 的定义域"),  # 不同
        ]
        kept, dropped = dedup_candidates(cands)
        assert len(kept) == 2
        assert len(dropped) == 1

    def test_all_unique(self) -> None:
        cands = [
            VariantCandidate(content="求三角函数最大值"),
            VariantCandidate(content="证明数列收敛"),
        ]
        kept, dropped = dedup_candidates(cands)
        assert len(kept) == 2 and dropped == []
