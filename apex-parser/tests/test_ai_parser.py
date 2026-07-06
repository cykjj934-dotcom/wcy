"""AI 解析（含本地兜底）测试。"""

from __future__ import annotations

from apex_deepseek.exceptions import BudgetExceededError

from apex_parser import (
    ParseSource,
    QuestionType,
    extract_knowledge_points,
    parse_question,
    parse_solution,
)


_AI_QUESTION = {
    "content": r"求函数 $f(x)=x^2$ 的导数",
    "conditions": ["f(x)=x^2"],
    "goal": "求 f'(x)",
    "answer": "2x",
    "category": "导数",
    "sub_category": "导数运算",
    "difficulty": 0.3,
    "question_type": "解答题",
    "knowledge_points": [
        {"name": "导数运算", "importance": 0.9, "role": "核心考点"},
    ],
}


def test_parse_question_ai(ai_client) -> None:
    client = ai_client(_AI_QUESTION)
    q = parse_question("求 f(x)=x^2 的导数", client)
    assert q.content.startswith("求函数")
    assert q.answer == "2x"
    assert q.category == "导数"
    assert q.question_type == QuestionType.SOLVE
    assert q.source == ParseSource.AI
    assert q.knowledge_points[0].name == "导数运算"
    assert q.confidence > 0.7


def test_parse_question_no_client_uses_local() -> None:
    q = parse_question("求函数 f(x)=x^2 的导数")
    assert q.source == ParseSource.LOCAL
    assert q.category == "导数"
    assert q.needs_review is True


def test_parse_question_fallback_on_api_error(ai_client) -> None:
    # 客户端调用抛预算异常 -> 回退本地
    client = ai_client(BudgetExceededError("预算超支"))
    q = parse_question("求函数 f(x)=x^2 的导数", client, allow_local_fallback=True)
    assert q.source == ParseSource.LOCAL


def test_parse_question_no_fallback_raises(ai_client) -> None:
    from apex_parser import AIParseError

    client = ai_client(BudgetExceededError("预算超支"))
    try:
        parse_question("题目", client, allow_local_fallback=False)
        assert False, "应抛 AIParseError"
    except AIParseError:
        pass


def test_parse_question_empty_raises() -> None:
    from apex_parser import AIParseError

    try:
        parse_question("   ")
        assert False
    except AIParseError:
        pass


def test_parse_solution_ai_with_verification(ai_client) -> None:
    steps_json = [
        {"index": 0, "content": "f'(x) = 2x", "is_key": True, "method": "求导"},
        {"index": 1, "content": "(x+1)^2 = x^2 + 2x + 1", "is_key": False, "method": "展开"},
    ]
    client = ai_client(steps_json)
    steps = parse_solution("解答...", problem="求导题", client=client, verify=True)
    assert len(steps) == 2
    assert steps[0].method == "求导"
    # 第二步是恒等式，apex-math 校验应为 True
    assert steps[1].verified is True


def test_parse_solution_local() -> None:
    steps = parse_solution("1. 求导得 2x；2. 令其为 0", verify=False)
    assert len(steps) == 2


def test_extract_knowledge_local() -> None:
    kps = extract_knowledge_points("求 f(x)=x^2 的导数并讨论单调性")
    names = {k.name for k in kps}
    assert "导数运算" in names
    assert "导数与单调性" in names


def test_extract_knowledge_ai(ai_client) -> None:
    kps_json = [
        {"name": "椭圆的标准方程", "importance": 0.9, "role": "核心考点"},
        {"name": "设而不求", "importance": 0.7, "role": "工具性知识点"},
    ]
    client = ai_client(kps_json)
    kps = extract_knowledge_points("椭圆题", client=client)
    assert len(kps) == 2
    assert kps[0].name == "椭圆的标准方程"


def test_extract_knowledge_ai_fallback(ai_client) -> None:
    client = ai_client(BudgetExceededError("超支"))
    kps = extract_knowledge_points("求导数", client=client)
    # 回退本地，仍能提取
    assert any(k.name == "导数运算" for k in kps)
