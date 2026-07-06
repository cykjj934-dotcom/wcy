"""重复检测测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.models import Question
from apex_library import (
    add_question,
    find_duplicates,
    is_duplicate,
    math_equivalent,
    text_similarity,
)


def test_text_similarity() -> None:
    assert text_similarity("求函数的导数", "求函数的导数") == 1.0
    assert text_similarity("求函数的导数", "求 函数 的 导数") == 1.0  # 规范化后相同
    assert text_similarity("完全不同的内容啊", "另一个题目呢") < 0.5


def test_math_equivalent() -> None:
    # 不等价的表达式
    assert math_equivalent("结果 $x+1$", "答案 $x+2$") is False
    # 含等价表达式（恒等式）
    assert math_equivalent("结果是 $(x+1)^2$", "答案 $x^2+2x+1$") is True
    assert math_equivalent("化简 $\\sin^2 x + \\cos^2 x$", "等于 $1$") is True
    # 无公式时不判等价
    assert math_equivalent("纯文字题目", "另一个纯文字") is False


def test_find_duplicates_text(db: Database) -> None:
    add_question(db, Question(content="求函数 f(x)=x^2 的导数和单调区间", answer=""))
    dups = find_duplicates(db, "求函数 f(x)=x^2 的导数和单调区间", threshold=0.9)
    assert len(dups) == 1
    assert dups[0].reason == "text"
    assert dups[0].similarity >= 0.9


def test_find_duplicates_math(db: Database) -> None:
    add_question(db, Question(content="计算 $(x+1)^2$ 的展开式", answer=""))
    # 题干文字不同，但数学表达式等价
    dups = find_duplicates(db, "展开 $x^2+2x+1$ 看看", threshold=0.95)
    assert any(d.reason == "math" for d in dups)


def test_find_duplicates_none(db: Database) -> None:
    add_question(db, Question(content="求导数", answer=""))
    assert find_duplicates(db, "完全不相关的三角函数题目内容", threshold=0.9) == []


def test_find_duplicates_excludes_self(db: Database) -> None:
    qid = add_question(db, Question(content="求函数 f(x)=x^2 的导数", answer=""))
    dups = find_duplicates(db, "求函数 f(x)=x^2 的导数", exclude_id=qid)
    assert dups == []


def test_is_duplicate(db: Database) -> None:
    add_question(db, Question(content="求函数 f(x)=x^2 的导数", answer=""))
    assert is_duplicate(db, "求函数 f(x)=x^2 的导数") is True
    assert is_duplicate(db, "毫不相干的全新题目内容") is False


def test_find_duplicates_sorted(db: Database) -> None:
    add_question(db, Question(content="求函数的导数和极值点位置", answer=""))
    add_question(db, Question(content="求函数的导数", answer=""))
    dups = find_duplicates(db, "求函数的导数", threshold=0.5)
    sims = [d.similarity for d in dups]
    assert sims == sorted(sims, reverse=True)
