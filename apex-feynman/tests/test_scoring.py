"""apex-feynman 五维评分 / 等级 / 反馈测试。"""

from __future__ import annotations

import pytest
from apex_deepseek import Problem

from apex_feynman import (
    BASE_FEYNMAN_XP,
    FeynmanGrade,
    FiveDimScore,
    build_feedback,
    feynman_xp,
    grade_for_score,
    local_score,
    render_feedback_markdown,
    score_explanation,
)


class TestGradeForScore:
    @pytest.mark.parametrize(
        "total,grade",
        [
            (100, FeynmanGrade.MASTER),
            (90, FeynmanGrade.MASTER),
            (89, FeynmanGrade.GOOD),
            (75, FeynmanGrade.GOOD),
            (60, FeynmanGrade.BASIC),
            (59, FeynmanGrade.INSUFFICIENT),
            (40, FeynmanGrade.INSUFFICIENT),
            (39, FeynmanGrade.NONE),
            (0, FeynmanGrade.NONE),
        ],
    )
    def test_boundaries(self, total: float, grade: FeynmanGrade) -> None:
        assert grade_for_score(total) is grade


class TestGradeMetadata:
    def test_master_multiplier(self) -> None:
        assert FeynmanGrade.MASTER.xp_multiplier == 3.0
        assert FeynmanGrade.MASTER.title == "费曼大师"
        assert "🏆" in FeynmanGrade.MASTER.achievement

    def test_none_multiplier(self) -> None:
        assert FeynmanGrade.NONE.xp_multiplier == 0.1
        assert FeynmanGrade.NONE.title == "还没理解"

    def test_all_grades_have_meta(self) -> None:
        for g in FeynmanGrade:
            assert g.title and g.achievement and g.min_score >= 0


class TestFeynmanXP:
    def test_master_xp(self) -> None:
        assert feynman_xp(FeynmanGrade.MASTER) == BASE_FEYNMAN_XP * 3.0

    def test_custom_base(self) -> None:
        assert feynman_xp(FeynmanGrade.BASIC, base_xp=10) == 10.0


class TestFiveDimScore:
    def test_total(self) -> None:
        s = FiveDimScore(20, 20, 20, 20, 20)
        assert s.total == 100.0

    def test_clamping(self) -> None:
        s = FiveDimScore(99, -5, 20, 20, 20)
        assert s.accuracy == 20.0 and s.completeness == 0.0

    def test_weakest_dimensions(self) -> None:
        s = FiveDimScore(accuracy=20, completeness=5, clarity=18, conciseness=3, depth=15)
        weak = s.weakest_dimensions(limit=2)
        assert weak == ["简洁性", "完整性"]

    def test_as_mapping_keys(self) -> None:
        s = FiveDimScore(10, 10, 10, 10, 10)
        assert set(s.as_mapping()) == {"准确性", "完整性", "清晰度", "简洁性", "深度理解"}

    def test_to_dict_has_total(self) -> None:
        assert "总分" in FiveDimScore(10, 10, 10, 10, 10).to_dict()


class TestLocalScore:
    def test_empty_explanation_low(self, problem: Problem) -> None:
        s = local_score(problem, "")
        assert s.total < 10

    def test_very_short(self, problem: Problem) -> None:
        s = local_score(problem, "对的")
        assert s.total < 30

    def test_good_explanation_scores_higher(self, problem: Problem, good_explanation: str) -> None:
        weak = local_score(problem, "就把参数移过去")
        good = local_score(problem, good_explanation)
        assert good.total > weak.total
        assert good.total >= 50

    def test_probe_answers_boost_depth(self, problem: Problem, good_explanation: str) -> None:
        without = local_score(problem, good_explanation)
        with_probes = local_score(
            problem, good_explanation, ["因为本质是恒成立问题，所以要取最值，这是原理所在"]
        )
        assert with_probes.depth >= without.depth

    def test_filler_penalizes_conciseness(self, problem: Problem) -> None:
        clean = local_score(problem, "因为要求范围所以分离参数求最值，前提是符号不变")
        filler = local_score(
            problem, "就是说那个反正就是把参数移过去就是说那个嗯反正求最值就是说"
        )
        assert filler.conciseness < clean.conciseness


class TestScoreExplanation:
    def test_local_when_no_client(self, problem: Problem, good_explanation: str) -> None:
        s = score_explanation(problem, good_explanation)
        assert isinstance(s, FiveDimScore)

    def test_ai_scoring(self, problem: Problem, make_client) -> None:
        client = make_client(
            [{"accuracy": 18, "completeness": 17, "clarity": 16, "conciseness": 19, "depth": 15}]
        )
        s = score_explanation(problem, "讲解", client=client)
        assert s.accuracy == 18 and s.total == 85.0

    def test_ai_failure_falls_back(self, problem: Problem, make_client, good_explanation: str) -> None:
        client = make_client([])  # 无响应 → 失败 → 本地兜底
        s = score_explanation(problem, good_explanation, client=client)
        assert isinstance(s, FiveDimScore) and s.total > 0


class TestFeedback:
    def test_local_feedback_structure(self, problem: Problem) -> None:
        score = FiveDimScore(accuracy=18, completeness=10, clarity=17, conciseness=19, depth=8)
        fb = build_feedback(score, problem, "讲解")
        assert fb.grade is grade_for_score(score.total)
        assert fb.strengths and fb.weaknesses and fb.suggestions
        assert fb.xp == feynman_xp(fb.grade)

    def test_perfect_has_default_weakness(self, problem: Problem) -> None:
        score = FiveDimScore(20, 20, 20, 20, 20)
        fb = build_feedback(score, problem, "完美讲解")
        assert fb.grade is FeynmanGrade.MASTER
        assert fb.weaknesses  # 兜底有一条

    def test_render_markdown(self, problem: Problem) -> None:
        score = FiveDimScore(18, 10, 17, 19, 8)
        fb = build_feedback(score, problem, "讲解")
        md = render_feedback_markdown(fb)
        assert "✅" in md and "📊" in md and "总分" in md
        assert "主要扣分项" in md  # 有低分维度

    def test_ai_feedback(self, problem: Problem, make_client) -> None:
        client = make_client(
            [{"strengths": ["思路清晰"], "weaknesses": ["漏了前提"],
              "supplements": ["补充反例"], "suggestions": ["先讲为什么"]}]
        )
        score = FiveDimScore(15, 15, 15, 15, 15)
        fb = build_feedback(score, problem, "讲解", client=client)
        assert fb.source == "ai"
        assert "思路清晰" in fb.strengths
