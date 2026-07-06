"""本地兜底解析测试。"""

from __future__ import annotations

from apex_parser import ParseSource, QuestionType, parse_question_local, parse_solution_local


def test_local_parse_derivative() -> None:
    q = parse_question_local("求函数 f(x)=x^2 的导数")
    assert q.category == "导数"
    assert q.question_type == QuestionType.SOLVE
    assert q.source == ParseSource.LOCAL
    assert q.needs_review is True


def test_local_parse_proof_type() -> None:
    q = parse_question_local("证明：√2 是无理数")
    assert q.question_type == QuestionType.PROOF


def test_local_parse_sequence() -> None:
    q = parse_question_local("已知等差数列{a_n}，求前n项和")
    assert q.category == "数列"


def test_local_parse_extracts_answer() -> None:
    q = parse_question_local("解方程 x^2-1=0  答案：x=±1")
    assert "x=" in q.answer or "±1" in q.answer
    # 题干应去掉答案段
    assert "答案" not in q.content


def test_local_parse_goal() -> None:
    q = parse_question_local("求函数 f(x)=x^2 的导数")
    assert "求" in q.goal


def test_local_solution_splits_numbered_steps() -> None:
    steps = parse_solution_local("1. 先求导 f'(x)=2x；2. 令 f'(x)=0；3. 所以 x=0")
    assert len(steps) == 3
    assert steps[0].index == 0


def test_local_solution_detects_method() -> None:
    steps = parse_solution_local("利用分离参数，把 a 移到一边")
    assert any(s.method == "分离参数" for s in steps)


def test_local_solution_key_step() -> None:
    steps = parse_solution_local("所以最终答案是 x=2")
    assert any(s.is_key for s in steps)


def test_local_solution_empty() -> None:
    assert parse_solution_local("") == []


def test_local_parse_fill_type() -> None:
    q = parse_question_local("填空：函数的最小值是 ___")
    assert q.question_type == QuestionType.FILL
