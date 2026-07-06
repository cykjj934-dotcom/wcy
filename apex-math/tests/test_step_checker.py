"""逐行推导校验测试。"""

from __future__ import annotations

from apex_math import StepStatus, check_steps


def test_correct_equation_chain() -> None:
    report = check_steps(["x^2 - 5x + 6 = 0", "(x-2)(x-3) = 0"])
    assert report.steps[0].status is StepStatus.CORRECT
    assert report.steps[1].status is StepStatus.CORRECT
    assert report.all_correct


def test_identity_simplification_chain() -> None:
    report = check_steps([
        "sin(x)^2 + cos(x)^2 = 1",
        "1 = 1",
    ])
    assert all(s.status is StepStatus.CORRECT for s in report.steps)


def test_detects_incorrect_step() -> None:
    # 第二步把方程改成了不等价的方程
    report = check_steps(["x^2 - 5x + 6 = 0", "(x-2)(x-4) = 0"])
    assert report.steps[1].status is StepStatus.INCORRECT
    assert not report.all_correct
    assert report.incorrect_count == 1


def test_expression_chain() -> None:
    report = check_steps(["(x+1)^2", "x^2 + 2x + 1", "x^2 + 2x + 1"])
    assert all(s.status is StepStatus.CORRECT for s in report.steps)


def test_detects_wrong_expansion() -> None:
    report = check_steps(["(x+1)^2", "x^2 + 1"])  # 漏了交叉项
    assert report.steps[1].status is StepStatus.INCORRECT


def test_continuation_with_leading_equals() -> None:
    report = check_steps(["(x+1)^2", "= x^2 + 2x + 1"])
    assert report.steps[1].status is StepStatus.CORRECT


def test_inequality_needs_ai() -> None:
    report = check_steps(["x + 1/x >= 2"])
    assert report.steps[0].status is StepStatus.NEEDS_AI
    assert report.needs_ai


def test_ai_checker_resolves_needs_ai() -> None:
    report = check_steps(["x + 1/x >= 2"], ai_checker=lambda step, ctx: True)
    assert report.steps[0].status is StepStatus.CORRECT


def test_ai_checker_rejects() -> None:
    report = check_steps(["x + 1/x >= 5"], ai_checker=lambda step, ctx: False)
    assert report.steps[0].status is StepStatus.INCORRECT


def test_empty_step() -> None:
    report = check_steps(["", "x = x"])
    assert report.steps[0].status is StepStatus.UNPARSEABLE


def test_summary_present() -> None:
    report = check_steps(["x^2 - 1 = (x-1)(x+1)"])
    assert report.summary
    assert report.correct_count == 1
