"""认知锚定提取测试。"""

from __future__ import annotations

from apex_deepseek import AnchorExtractor, CognitiveAnchor, estimate_compression


def test_extract_attempted_method() -> None:
    a = AnchorExtractor().extract(CognitiveAnchor(), "我试了分离参数，但是卡住了")
    assert "分离参数" in a.attempted_methods


def test_extract_stuck_point() -> None:
    a = AnchorExtractor().extract(CognitiveAnchor(), "这一步我不会，不知道怎么处理绝对值")
    assert a.stuck_points  # 记录了卡壳


def test_extract_formula() -> None:
    a = AnchorExtractor().extract(CognitiveAnchor(), "我知道 sin^2+cos^2=1")
    assert any("=" in f for f in a.known_formulas)


def test_extract_agreed_conclusion_on_affirmation() -> None:
    a = AnchorExtractor().extract(
        CognitiveAnchor(), "所以导数是 2x", ai_text="对，完全正确！"
    )
    assert a.agreed_conclusions


def test_extract_misconception_on_correction() -> None:
    a = AnchorExtractor().extract(
        CognitiveAnchor(), "我觉得可以直接约分",
        ai_text="注意，这里其实不能直接约分，定义域会变",
    )
    assert a.misconceptions


def test_no_duplicate_methods() -> None:
    ex = AnchorExtractor()
    anchor = CognitiveAnchor()
    ex.extract(anchor, "用分离参数")
    ex.extract(anchor, "再用分离参数")
    assert anchor.attempted_methods.count("分离参数") == 1


def test_cap_per_category() -> None:
    ex = AnchorExtractor()
    anchor = CognitiveAnchor()
    for i in range(10):
        ex.extract(anchor, f"我不会第{i}步")
    assert len(anchor.stuck_points) <= 5  # 控制体积


def test_compression_ratio() -> None:
    anchor = CognitiveAnchor(agreed_conclusions=["导数是2x"], stuck_points=["求极值"])
    ratio = estimate_compression(1000, anchor)
    assert ratio > 1  # 1000 字对话压缩到很小的锚定


def test_compression_empty_anchor() -> None:
    ratio = estimate_compression(500, CognitiveAnchor())
    assert ratio >= 1


def test_anchor_to_dict() -> None:
    anchor = CognitiveAnchor(hint_level=3, current_strategy="数形结合")
    d = anchor.to_dict()
    assert d["hint_level"] == 3
    assert d["current_strategy"] == "数形结合"
