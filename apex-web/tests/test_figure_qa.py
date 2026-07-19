"""配图视觉质检闭环的集成测试。

v5.9 修复：spec_plot 模块从未提交到仓库，测试通过 monkeypatch 模块级导入。
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock
import sys


_PNG_HEADER = b"\x89PNG\r\n\x1a\n"

# 确定性求解器（core/solid_spec.py）覆盖棱柱/棱锥/正方体，命中即走快路径、
# 不调模型。本文件测的是**模型兜底分支**，因此题面必须挑求解器认不出的
# 形状——圆锥不在其覆盖范围内。
_FALLBACK_Q = "如图，圆锥 SO 的底面半径为 2，母线长为 4…"

_LARGE_SVG = "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='300'>" + "x" * 600 + "</svg>"


def _setup_mocks(monkeypatch):
    """设置 spec_plot 和 renderer 的 mock。"""
    # Mock spec_plot（模块从未提交）
    mock_sp = MagicMock()
    mock_fig = MagicMock()
    mock_fig.close = MagicMock()
    mock_sp.plot_spec = MagicMock(return_value=mock_fig)
    sys.modules["apex_graphics.spec_plot"] = mock_sp

    # Mock renderer.save 和 renderer.to_png
    # 注意：必须在 import apex_web.core.courses 之前 patch，
    # 因为 courses 内部用 from ... import save, to_png 创建了局部绑定
    import apex_graphics.renderer as renderer
    monkeypatch.setattr(renderer, "save", MagicMock(side_effect=lambda fig, path, **kw: path.write_text(_LARGE_SVG)))
    monkeypatch.setattr(renderer, "to_png", MagicMock(return_value=_PNG_HEADER + b"x" * 1000))


def test_qa_fail_triggers_critique_retry_and_file_saved(tmp_path, monkeypatch):
    _setup_mocks(monkeypatch)

    calls = {"gen": [], "review": 0}

    def fake_gen(content, *, timeout=90, critique=None):
        calls["gen"].append(critique)
        if len(calls["gen"]) == 1:
            return {"kind": "solid", "points": {"A": [0,0,0], "B": [2,0,0], "C": [1,1,0], "P": [0.5,0.5,1.6]}}
        else:
            return {**{"kind": "solid", "points": {"A": [0,0,0], "B": [2,0,0], "C": [1,1,0], "P": [0.5,0.5,1.6]}}, "right_angles": [{"at": "A", "a": "P", "b": "B"}]}

    def fake_review(content, png_bytes, *, timeout=60):
        calls["review"] += 1
        assert png_bytes[:8] == _PNG_HEADER, f"Not PNG: {png_bytes[:8]}"
        if calls["review"] == 1:
            return {"pass": False, "problems": ["直角标记应在 A 处而非 B 处"]}
        return {"pass": True, "problems": []}

    from apex_web.core import figure_spec as fs
    monkeypatch.setattr(fs, "generate_figure_spec", fake_gen)
    monkeypatch.setattr(fs, "review_figure", fake_review)

    from apex_web.core import courses
    dest = tmp_path / "fig.svg"
    result = courses._generate_figure_via_spec(_FALLBACK_Q, dest)
    assert result is True, f"Expected True, got {result}"
    assert dest.is_file() and dest.stat().st_size > 500
    assert calls["gen"][0] is None
    assert "直角标记" in (calls["gen"][1] or "")
    assert calls["review"] == 2


def test_qa_unavailable_falls_through_and_still_saves(tmp_path, monkeypatch):
    _setup_mocks(monkeypatch)

    gen_count = {"n": 0}

    def fake_gen(content, *, timeout=90, critique=None):
        gen_count["n"] += 1
        assert critique is None
        return {"kind": "solid", "points": {"A": [0,0,0], "B": [2,0,0], "C": [1,1,0], "P": [0.5,0.5,1.6]}}

    from apex_web.core import figure_spec as fs
    monkeypatch.setattr(fs, "generate_figure_spec", fake_gen)
    monkeypatch.setattr(fs, "review_figure", lambda *a, **k: None)

    from apex_web.core import courses
    dest = tmp_path / "fig.svg"
    result = courses._generate_figure_via_spec(_FALLBACK_Q, dest)
    assert result is True
    assert dest.is_file()
    assert gen_count["n"] == 1


def test_qa_second_fail_keeps_best_effort_figure(tmp_path, monkeypatch):
    _setup_mocks(monkeypatch)

    gen_count = {"n": 0}

    def fake_gen(content, *, timeout=90, critique=None):
        gen_count["n"] += 1
        return {"kind": "solid", "points": {"A": [0,0,0], "B": [2,0,0], "C": [1,1,0], "P": [0.5,0.5,1.6]}}

    def fake_review(content, png_bytes, *, timeout=60):
        return {"pass": False, "problems": ["图形完全错误"]}

    from apex_web.core import figure_spec as fs
    monkeypatch.setattr(fs, "generate_figure_spec", fake_gen)
    monkeypatch.setattr(fs, "review_figure", fake_review)

    from apex_web.core import courses
    dest = tmp_path / "fig.svg"
    result = courses._generate_figure_via_spec(_FALLBACK_Q, dest)
    assert result is True or dest.is_file()


def test_deterministic_fast_path_skips_model(tmp_path, monkeypatch):
    """标准立体几何走确定性求解器：一次模型调用都不应发生。

    回归意义：让模型算坐标既贵又不准——一次配图最坏 4 次规格调用 + 2 次
    视觉审图，且生产实测模型会把「PA=PB=PC、O 为中心」的顶点放到 A 正上方。
    这条快路径把这类题的成本降到零 token。
    """
    _setup_mocks(monkeypatch)

    called = {"gen": 0, "review": 0}

    def fake_gen(content, *, timeout=90, critique=None):
        called["gen"] += 1
        return None

    from apex_web.core import figure_spec as fs
    monkeypatch.setattr(fs, "generate_figure_spec", fake_gen)
    monkeypatch.setattr(fs, "review_figure",
                        lambda *a, **k: called.__setitem__("review", called["review"] + 1))

    from apex_web.core import courses
    dest = tmp_path / "fig.svg"
    ok = courses._generate_figure_via_spec(
        "如图，在正方体 $ABCD-A_1B_1C_1D_1$ 中，E 为 AB 的中点…", dest)

    assert ok is True
    assert dest.is_file() and dest.stat().st_size > 500
    assert called["gen"] == 0, "标准形状不应调用模型"
    assert called["review"] == 0, "确定性图无需视觉质检"
