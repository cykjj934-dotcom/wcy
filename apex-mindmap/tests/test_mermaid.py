"""apex-mindmap Mermaid / Markdown 格式测试。"""

from __future__ import annotations

from apex_db import Database

from apex_mindmap import (
    generate_full_mindmap,
    mastery_emoji,
    to_markdown,
    to_mermaid,
)
from apex_mindmap.models import Mindmap, MindmapKind, MindNode


def _sample() -> Mindmap:
    root = MindNode("知识体系", question_count=2)
    cat = root.add_child(MindNode("函数（含括号）", mastery=0.9, question_count=2, accuracy=0.5))
    cat.add_child(MindNode("子题 (x+1)", mastery=0.3, question_count=1, question_id=7))
    return Mindmap(root, "测试导图", MindmapKind.FULL)


class TestMasteryEmoji:
    def test_levels(self) -> None:
        assert mastery_emoji(0.9) == "🟢"
        assert mastery_emoji(0.7) == "🟡"
        assert mastery_emoji(0.3) == "🔴"
        assert mastery_emoji(None) == "⚪"


class TestMermaid:
    def test_starts_with_mindmap(self) -> None:
        assert to_mermaid(_sample()).splitlines()[0] == "mindmap"

    def test_root_circle(self) -> None:
        lines = to_mermaid(_sample()).splitlines()
        assert lines[1].strip().startswith("root((")

    def test_escapes_ascii_parens(self) -> None:
        # ASCII 括号会破坏 mermaid 语法 → 转全角。
        out = to_mermaid(_sample())
        assert "(x+1)" not in out  # ASCII 括号已被转义
        assert "（x+1）" in out

    def test_includes_emoji(self) -> None:
        out = to_mermaid(_sample())
        assert "🟢" in out and "🔴" in out

    def test_real_db(self, map_db: Database) -> None:
        out = to_mermaid(generate_full_mindmap(map_db))
        assert out.startswith("mindmap")
        assert "函数" in out


class TestMarkdown:
    def test_heading(self) -> None:
        assert to_markdown(_sample()).startswith("# 测试导图")

    def test_nested_bullets(self) -> None:
        out = to_markdown(_sample())
        assert "- 🟢 函数" in out
        assert "    - 🔴 子题" in out  # 深度缩进

    def test_keeps_ascii_in_markdown(self) -> None:
        # Markdown 不需要转义括号。
        assert "(x+1)" in to_markdown(_sample())

    def test_real_db(self, map_db: Database) -> None:
        out = to_markdown(generate_full_mindmap(map_db))
        assert out.startswith("#") and "函数" in out
