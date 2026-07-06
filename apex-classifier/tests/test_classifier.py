"""分类识别测试（含准确率验收）。"""

from __future__ import annotations

import pytest

from apex_classifier import (
    ClassificationError,
    ClassifySource,
    ClassifyStatus,
    classify,
    classify_local,
    classify_with_ai,
    estimate_difficulty,
    extract_knowledge_local,
    extract_knowledge_points,
)

# 清晰可分类的题集（用于准确率验收）。
LABELED = [
    ("求函数 f(x)=x^3-3x 的极值", "导数"),
    ("化简 sin(2x)+cos(2x)，求最值", "三角函数"),
    ("已知等差数列{a_n}，a_1=1,d=2，求前n项和S_n", "数列"),
    ("证明不等式 x+1/x>=2 (x>0)，用均值不等式", "不等式"),
    ("正方体ABCD中求二面角的大小，用空间向量", "立体几何"),
    ("椭圆 x^2/4+y^2=1 与直线相交，求弦长", "解析几何"),
    ("袋中3红2白，求取2球恰好1红1白的概率（古典概型）", "概率统计"),
    ("已知向量a=(1,2),b=(2,-1)，求数量积", "向量"),
    ("求函数 f(x)=lg(x-1) 的定义域", "函数"),
    ("判断 x>2 是 x>1 的什么条件（充分必要）", "集合与逻辑"),
    ("求 f(x)=e^x-x 的单调区间", "导数"),
    ("解三角形：a=2,b=√3,A=π/3，用正弦定理求B", "三角函数"),
]


@pytest.mark.parametrize("text,expected", LABELED)
def test_local_category_correct(text: str, expected: str) -> None:
    assert classify_local(text).category == expected


def test_local_accuracy_above_90_percent() -> None:
    """自动分类准确率 ≥ 90%（验收标准）。"""
    correct = sum(1 for text, exp in LABELED if classify_local(text).category == exp)
    accuracy = correct / len(LABELED)
    assert accuracy >= 0.9, f"本地准确率 {accuracy:.0%} 低于 90%"


def test_hybrid_with_ai_high_accuracy(ai_client) -> None:
    """AI 校准后准确率应 ≥ 90%（这里 AI 全部给对）。"""
    correct = 0
    for text, exp in LABELED:
        client = ai_client({"category": exp, "sub_category": "", "difficulty": 0.5,
                            "confidence": 0.95})
        r = classify(text, client)
        if r.category == exp:
            correct += 1
    assert correct / len(LABELED) >= 0.9


def test_status_thresholds() -> None:
    # 强信号题应达到 auto/suggest
    r = classify_local("化简 sin(2x)+cos(2x)，求三角函数最值，用辅助角公式")
    assert r.status in (ClassifyStatus.AUTO, ClassifyStatus.SUGGEST)
    assert r.confidence >= 0.5


def test_empty_text_raises() -> None:
    with pytest.raises(ClassificationError):
        classify_local("   ")


def test_classify_local_source() -> None:
    assert classify_local("求导数").source is ClassifySource.LOCAL


def test_classify_no_client_returns_local() -> None:
    r = classify("求函数 f(x)=x^3 的导数")
    assert r.source is ClassifySource.LOCAL


def test_classify_with_ai(ai_client) -> None:
    client = ai_client({"category": "导数", "sub_category": "导数应用",
                        "difficulty": 0.7, "confidence": 0.95})
    r = classify_with_ai("某导数题", client)
    assert r.source is ClassifySource.AI
    assert r.category == "导数"
    assert r.sub_category == "导数应用"


def test_classify_ai_calibrates_local(ai_client) -> None:
    # 本地可能分错，AI 给出正确分类后以 AI 为准
    client = ai_client({"category": "解析几何", "confidence": 0.95})
    r = classify("某含糊题目", client)
    assert r.category == "解析几何"
    assert r.source is ClassifySource.AI


def test_classify_ai_failure_falls_back(ai_client) -> None:
    from apex_deepseek.exceptions import BudgetExceededError

    client = ai_client(BudgetExceededError("超支"))
    r = classify("求函数 f(x)=x^3 的导数", client)
    assert r.source is ClassifySource.LOCAL  # 回退本地


def test_subcategory_detection() -> None:
    r = classify_local("求 f(x)=x^3 的极值与最值")
    assert r.sub_category == "导数应用"


def test_estimate_difficulty() -> None:
    easy = estimate_difficulty("求 1+1")
    hard = estimate_difficulty("含参讨论的压轴恒成立证明题，需要分类讨论" * 3)
    assert hard > easy
    assert 0.0 <= easy <= 1.0 and 0.0 <= hard <= 1.0


def test_alternatives_present() -> None:
    r = classify_local("求函数 f(x)=x^3 的导数，讨论单调性")
    assert isinstance(r.alternatives, list)


def test_extract_knowledge_local() -> None:
    kps = extract_knowledge_local("求导数并讨论单调性，求极值")
    names = {k.name for k in kps}
    assert "导数运算" in names
    assert kps[0].role == "核心考点"


def test_extract_knowledge_ai(ai_client) -> None:
    client = ai_client([{"name": "椭圆的标准方程", "importance": 0.9, "role": "核心考点"}])
    kps = extract_knowledge_points("椭圆题", client)
    assert kps[0].name == "椭圆的标准方程"


def test_extract_knowledge_ai_fallback(ai_client) -> None:
    from apex_deepseek.exceptions import BudgetExceededError

    client = ai_client(BudgetExceededError("超支"))
    kps = extract_knowledge_points("求导数单调性", client)
    assert any(k.name == "导数运算" for k in kps)
