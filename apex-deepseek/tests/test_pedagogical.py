"""教育学动态调控测试。"""

from __future__ import annotations

from apex_deepseek import (
    CognitiveAnchor,
    Problem,
    UserLearningState,
    adjust_hint_level,
    build_socratic_prompt,
    recommend_strategy,
)


def test_adjust_hint_level_stuck_lowers() -> None:
    # 连续答错 → 给更具体提示（层级降低）
    level = adjust_hint_level(UserLearningState(recent_wrong_streak=3), base_level=3)
    assert level == 1


def test_adjust_hint_level_high_skill_raises() -> None:
    level = adjust_hint_level(
        UserLearningState(accuracy=0.9, recent_correct_streak=3), base_level=3
    )
    assert level >= 4


def test_adjust_hint_level_clamped() -> None:
    assert adjust_hint_level(UserLearningState(recent_wrong_streak=10), base_level=1) == 1
    assert adjust_hint_level(
        UserLearningState(accuracy=1.0, recent_correct_streak=10), base_level=5
    ) == 5


def test_recommend_strategy_hard_problem() -> None:
    s = recommend_strategy(
        UserLearningState(accuracy=0.4, recent_wrong_streak=2),
        Problem(content="压轴题", difficulty=0.9),
    )
    assert s.pace == "slow"
    assert s.focus == "基础夯实"
    assert s.tone == "鼓励信心"
    assert s.notes


def test_recommend_strategy_easy_problem_good_state() -> None:
    s = recommend_strategy(
        UserLearningState(accuracy=0.9, recent_correct_streak=4),
        Problem(content="送分题", difficulty=0.2),
    )
    assert s.pace == "fast"
    assert s.focus == "拓展挑战"


def test_concept_error_lowers_hint() -> None:
    base = recommend_strategy(
        UserLearningState(accuracy=0.6), Problem(content="x", difficulty=0.5)
    )
    with_concept = recommend_strategy(
        UserLearningState(accuracy=0.6, error_types=["概念混淆"]),
        Problem(content="x", difficulty=0.5),
    )
    assert with_concept.hint_level <= base.hint_level


def test_build_socratic_prompt_structure() -> None:
    prompt = build_socratic_prompt(
        Problem(content="求 f(x)=x^2 的导数", answer="2x", knowledge_points=["导数运算"]),
        UserLearningState(accuracy=0.7, attempts_on_current=1, recent_wrong_streak=1),
        CognitiveAnchor(agreed_conclusions=["已知幂函数求导法则"], current_strategy="先回顾定义"),
        hint_level=3,
    )
    assert "苏格拉底" in prompt
    assert "求 f(x)=x^2 的导数" in prompt
    assert "认知锚定" in prompt
    assert "70%" in prompt  # 正确率
    assert "第 3 层级" in prompt


def test_build_socratic_prompt_without_anchor() -> None:
    prompt = build_socratic_prompt(
        Problem(content="题目"), UserLearningState(), CognitiveAnchor(), hint_level=1
    )
    # 空锚定不应渲染认知锚定块
    assert "认知锚定" not in prompt
    assert "题目" in prompt
