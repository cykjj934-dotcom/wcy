"""apex-mindmap 生成器 + 四类导图 + 导出/保存测试。"""

from __future__ import annotations

import pytest

from apex_db import Database

from apex_mindmap import (
    EmptyMindmapError,
    Mindmap,
    MindmapGenerator,
    MindmapKind,
    MindNode,
    UnknownFormatError,
    export_mindmap,
    generate_category_mindmap,
    generate_full_mindmap,
    generate_mistake_mindmap,
    generate_monthly_mindmap,
    save_mindmap,
)


class TestFullMap:
    def test_structure(self, map_db: Database) -> None:
        mm = generate_full_mindmap(map_db)
        assert mm.kind is MindmapKind.FULL
        labels = [c.label for c in mm.root.children]
        assert "函数" in labels and "三角函数" in labels

    def test_no_redundant_same_name(self, map_db: Database) -> None:
        # 知识点根名「函数概念」≠ 分类「函数」，正常嵌套；同名时应被合并。
        mm = generate_full_mindmap(map_db)
        fn = next(c for c in mm.root.children if c.label == "函数")
        child_labels = [c.label for c in fn.children]
        assert "函数" not in child_labels  # 不应出现 函数→函数

    def test_question_counts(self, map_db: Database) -> None:
        mm = generate_full_mindmap(map_db)
        assert mm.root.question_count == 3  # 共 3 题

    def test_leaf_has_question_id(self, map_db: Database) -> None:
        mm = generate_full_mindmap(map_db)
        leaves = [n for n in mm.walk() if n.question_id is not None]
        assert leaves and all(n.is_leaf for n in leaves)


class TestCategoryMap:
    def test_structure(self, map_db: Database) -> None:
        mm = generate_category_mindmap(map_db, "函数")
        assert mm.kind is MindmapKind.CATEGORY
        assert mm.root.label == "函数"
        assert mm.root.question_count == 2

    def test_empty_category(self, map_db: Database) -> None:
        mm = generate_category_mindmap(map_db, "不存在分类")
        assert mm.is_empty


class TestMonthlyMap:
    def test_branches(self, map_db: Database) -> None:
        mm = generate_monthly_mindmap(map_db, 2026, 6)
        assert mm.kind is MindmapKind.MONTHLY
        labels = [c.label for c in mm.root.children]
        assert labels == ["新增知识点", "已掌握", "薄弱内容", "好题精选"]

    def test_premium_in_branch(self, map_db: Database) -> None:
        mm = generate_monthly_mindmap(map_db, 2026, 6)
        premium = next(c for c in mm.root.children if c.label == "好题精选")
        assert premium.children  # q1 是好题且本月作答

    def test_weak_branch_populated(self, map_db: Database) -> None:
        mm = generate_monthly_mindmap(map_db, 2026, 6)
        weak = next(c for c in mm.root.children if c.label == "薄弱内容")
        # 未复习 → 掌握度低 → 薄弱分支有内容。
        assert weak.children

    def test_invalid_month(self, map_db: Database) -> None:
        from apex_mindmap.exceptions import MindmapError

        with pytest.raises(MindmapError):
            generate_monthly_mindmap(map_db, 2026, 13)

    def test_empty_month(self, map_db: Database) -> None:
        mm = generate_monthly_mindmap(map_db, 2020, 1)
        assert mm.root.question_count == 0


class TestMistakeMap:
    def test_structure(self, map_db: Database) -> None:
        mm = generate_mistake_mindmap(map_db)
        assert mm.kind is MindmapKind.MISTAKE
        # 函数错 1 题（q1），三角函数错 1 题（q3）。
        assert mm.root.question_count == 2

    def test_highlights_most_wrong(self, map_db: Database) -> None:
        mm = generate_mistake_mindmap(map_db)
        # 第一个分类（错最多）带 ⚠️。
        assert mm.root.children[0].label.startswith("⚠️")

    def test_leaf_wrong_count(self, map_db: Database) -> None:
        mm = generate_mistake_mindmap(map_db)
        leaves = [n for n in mm.walk() if n.question_id is not None]
        assert all("错" in n.label for n in leaves)


class TestGeneratorFacade:
    def test_all_methods(self, map_db: Database) -> None:
        gen = MindmapGenerator(map_db)
        assert gen.full().kind is MindmapKind.FULL
        assert gen.category("函数").kind is MindmapKind.CATEGORY
        assert gen.monthly(2026, 6).kind is MindmapKind.MONTHLY
        assert gen.mistakes().kind is MindmapKind.MISTAKE

    def test_export(self, map_db: Database) -> None:
        gen = MindmapGenerator(map_db)
        mm = gen.full()
        assert gen.export(mm, "mermaid").startswith("mindmap")
        assert "#" in gen.export(mm, "markdown")
        assert "opml" in gen.export(mm, "opml")

    def test_export_aliases(self, map_db: Database) -> None:
        mm = generate_full_mindmap(map_db)
        assert export_mindmap(mm, "mmd").startswith("mindmap")
        assert export_mindmap(mm, "md").startswith("#")

    def test_export_unknown_format(self, map_db: Database) -> None:
        with pytest.raises(UnknownFormatError):
            export_mindmap(generate_full_mindmap(map_db), "pdf")

    def test_export_empty_raises(self) -> None:
        empty = Mindmap(MindNode("空"), "空图", MindmapKind.FULL)
        with pytest.raises(EmptyMindmapError):
            export_mindmap(empty, "mermaid")

    def test_save_infers_format(self, map_db: Database, tmp_path) -> None:
        gen = MindmapGenerator(map_db)
        mm = gen.full()
        p1 = gen.save(mm, tmp_path / "m.opml")
        p2 = gen.save(mm, tmp_path / "m.md")
        assert "opml" in p1.read_text(encoding="utf-8")
        assert p2.read_text(encoding="utf-8").startswith("#")

    def test_save_default_markdown(self, map_db: Database, tmp_path) -> None:
        mm = generate_full_mindmap(map_db)
        p = save_mindmap(mm, tmp_path / "m.unknownext")
        assert p.read_text(encoding="utf-8").startswith("#")
