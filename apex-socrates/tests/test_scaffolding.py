"""apex-socrates 动态脚手架 / 提示层级测试。"""

from __future__ import annotations

import pytest

from apex_socrates import (
    HINT_SPECS,
    MAX_LEVEL,
    MIN_LEVEL,
    ErrorAnalysis,
    HintKind,
    SocraticErrorType,
    build_hint,
    clamp_level,
    decide_scaffold,
    ladder_level,
    level_to_kind,
    next_scaffold_level,
    recommend_difficulty,
)
from apex_deepseek import CognitiveAnchor, Problem


class TestLadder:
    @pytest.mark.parametrize(
        "wrong,expected", [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6), (9, 6), (0, 1)]
    )
    def test_ladder_level(self, wrong: int, expected: int) -> None:
        assert ladder_level(wrong) == expected

    def test_clamp(self) -> None:
        assert clamp_level(0) == MIN_LEVEL
        assert clamp_level(99) == MAX_LEVEL
        assert clamp_level(3) == 3

    def test_level_to_kind(self) -> None:
        assert level_to_kind(1) is HintKind.DIRECTION
        assert level_to_kind(5) is HintKind.FULL_REASONING
        assert level_to_kind(6) is HintKind.FULL_ANSWER

    def test_all_levels_have_specs(self) -> None:
        for lvl in range(MIN_LEVEL, MAX_LEVEL + 1):
            assert lvl in HINT_SPECS


class TestDynamicAdjust:
    def test_correct_raises_abstract(self) -> None:
        # 答对 → 更抽象（层级数变小）。
        assert next_scaffold_level(3, was_correct=True) == 2

    def test_wrong_lowers_concrete(self) -> None:
        # 答错 → 更具体（层级数变大）。
        assert next_scaffold_level(3, was_correct=False) == 4

    def test_clamped(self) -> None:
        assert next_scaffold_level(1, was_correct=True) == 1
        assert next_scaffold_level(6, was_correct=False) == 6


class TestRecommendDifficulty:
    def test_streak_up(self) -> None:
        assert recommend_difficulty(2, 0) == "提升"

    def test_streak_down(self) -> None:
        assert recommend_difficulty(0, 2) == "降低"

    def test_neutral(self) -> None:
        assert recommend_difficulty(1, 1) == "保持"


class TestDecideScaffold:
    def test_correct_decision(self) -> None:
        analysis = ErrorAnalysis(SocraticErrorType.CORRECT, is_correct=True)
        d = decide_scaffold(analysis, wrong_count=0, correct_streak=3)
        assert d.hint_level == MIN_LEVEL
        assert d.difficulty_suggestion == "提升"
        assert not d.give_full_answer

    def test_no_idea_starts_direction(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.NO_IDEA), wrong_count=1)
        assert d.hint_level == 1
        assert d.hint_kind is HintKind.DIRECTION

    def test_concept_confusion_bumps_concrete(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.CONCEPT_CONFUSION), wrong_count=1)
        # 概念混淆在阶梯基础上更具体一档。
        assert d.hint_level == 2

    def test_concept_bump_capped_below_answer(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.CONCEPT_CONFUSION), wrong_count=5,
                            max_rounds=5)
        assert d.hint_level <= MAX_LEVEL - 1
        assert not d.give_full_answer

    def test_full_reasoning_at_round5(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.CALCULATION_SLIP), wrong_count=5,
                            max_rounds=5)
        assert d.hint_level == 5
        assert d.hint_kind is HintKind.FULL_REASONING
        assert not d.give_full_answer

    def test_full_answer_after_max_rounds(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.CALCULATION_SLIP), wrong_count=6,
                            max_rounds=5)
        assert d.give_full_answer
        assert d.hint_level == MAX_LEVEL

    def test_wrong_streak_lowers_difficulty(self) -> None:
        d = decide_scaffold(ErrorAnalysis(SocraticErrorType.METHOD_IMPROPER), wrong_count=3)
        assert d.difficulty_suggestion == "降低"


class TestBuildHintLocal:
    def setup_method(self) -> None:
        self.problem = Problem(content="求定义域", answer="(1,3)", knowledge_points=["定义域"])
        self.anchor = CognitiveAnchor()

    @pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
    def test_local_hint_no_answer_leak(self, level: int) -> None:
        analysis = ErrorAnalysis(SocraticErrorType.CONCEPT_CONFUSION, error_detail="忽略真数>0")
        hint = build_hint(level, self.problem, analysis, self.anchor)
        assert hint.source == "local"
        assert hint.level == level
        # 1-5 级不直接给出答案文本。
        assert self.problem.answer not in hint.content

    def test_level6_gives_answer(self) -> None:
        analysis = ErrorAnalysis(SocraticErrorType.CONCEPT_CONFUSION, error_detail="忽略真数>0")
        hint = build_hint(6, self.problem, analysis, self.anchor)
        assert self.problem.answer in hint.content
        assert "错题本" in hint.content

    def test_clamps_out_of_range(self) -> None:
        analysis = ErrorAnalysis(SocraticErrorType.NO_IDEA)
        assert build_hint(99, self.problem, analysis, self.anchor).level == MAX_LEVEL
        assert build_hint(0, self.problem, analysis, self.anchor).level == MIN_LEVEL


class TestBuildHintAI:
    def test_ai_hint_used(self, make_client) -> None:
        client = make_client(["想想对数真数需要满足什么条件？"])
        analysis = ErrorAnalysis(SocraticErrorType.CONCEPT_CONFUSION, error_detail="真数>0")
        hint = build_hint(2, Problem(content="求定义域", knowledge_points=["定义域"]),
                          analysis, CognitiveAnchor(), client=client)
        assert hint.source == "ai"
        assert "真数" in hint.content

    def test_ai_failure_falls_back_local(self, make_client) -> None:
        # 空响应脚本 → 调用即抛 APIError(DeepSeekError) → 回退本地。
        client = make_client([])
        analysis = ErrorAnalysis(SocraticErrorType.NO_IDEA)
        hint = build_hint(1, Problem(content="题"), analysis, CognitiveAnchor(), client=client)
        assert hint.source == "local"
